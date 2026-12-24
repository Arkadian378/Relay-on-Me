"""Replay selected and final State v3 weights on the same unused eval radio streams."""
import argparse
import json

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from relay_on_me.inspection02.parallel import ParallelEnv
from .ablation_report import step_endpoint
from .cooperation import record, settings
from .cooperation_policies import Trace
from .evaluate import policies, write_json

VARIANTS = ("full", "no-crossing", "no-support")
STAGES = ("selected", "final")


def checkpoints(selected, final):
    """Run a shared endpoint once and preserve both roles in the manifest."""
    groups = {}
    for role, name in zip(STAGES, (selected, final)):
        groups.setdefault(safe_name(name), []).append(role)
    return groups


def load_runs(paths, seed):
    from .trainer import schedule

    sources, groups = {}, {v: {} for v in VARIANTS}
    expected = schedule("eval", seed, 0, 20)
    common = None
    for path in paths:
        cfg = json.loads((path/"config.json").read_bytes())
        params = cfg["config"]
        variant = params.pop("ablation") or "full"
        init = params.pop("init_seed")
        if (variant not in groups or type(init) is not int or cfg["resume"] is not None
                or params["seed"] != seed or params["state_version"] != 3 or params["mode"] != "state"
                or cfg["updates"] is not None or cfg["eval_episodes"] != 20):
            raise ValueError(f"Unexpected run settings in {path}")
        if common is not None and cfg != common:
            raise ValueError("Runs must share the same training settings and step target")
        common = cfg
        summary = json.loads((path/"validation-summary.json").read_bytes())
        selected = summary["selected"]
        endpoint = step_endpoint(path, cfg)
        if (summary["cases"] != expected or summary["ranking"][0]["checkpoint"] != selected
                or endpoint["checkpoint"] not in {r["checkpoint"] for r in summary["ranking"]}):
            raise ValueError(f"Invalid validation selection in {path}")
        for filename, roles in checkpoints(selected, endpoint["checkpoint"]).items():
            models, origins = policies([path/"checkpoints"/filename])
            key = next(reversed(models))
            model, src = models[key], origins[key]
            label = f"{variant}-{init}-{roles[0]}"
            if (label in sources or key+".pt" != filename or model.mode != "state"
                    or model.state_version != 3 or (model.ablation or "full") != variant
                    or origins["initial"].get("init_seed") != init or origins["initial"]["seed"] != seed
                    or ("final" in roles and src["steps"] != endpoint["steps"])):
                raise ValueError(f"Duplicate or mismatched checkpoint in {path}")
            groups[variant][label] = model
            sources[label] = dict(src, state_version=3, init_seed=init, variant=variant,
                                  roles=roles, run=path.name)
    validate_sources(sources)
    return groups, sources, common


def validate_sources(sources):
    labels = {}
    for label, src in sources.items():
        variant, init, roles = src["variant"], src["init_seed"], src["roles"]
        if (variant not in VARIANTS or roles not in (["selected"], ["final"], list(STAGES))
                or label != f"{variant}-{init}-{roles[0]}"):
            raise ValueError("Invalid checkpoint identity")
        for role in roles:
            key = variant, init, role
            if key in labels:
                raise ValueError("Duplicate checkpoint role")
            labels[key] = label
    seeds = sorted({s["init_seed"] for s in sources.values()})
    if not seeds or len(labels) != len(seeds)*len(VARIANTS)*len(STAGES):
        raise ValueError("Each initialization requires every variant and both stages")
    for seed in seeds:
        for variant in VARIANTS:
            a, b = (labels[variant, seed, stage] for stage in STAGES)
            if a != b and (sources[a]["run"] != sources[b]["run"]
                           or sources[a]["steps"] >= sources[b]["steps"]):
                raise ValueError("Expected distinct, ordered checkpoints from one run")
    return labels, seeds


def replay(models, cases, workers, variant):
    from .trainer import collect

    ablation = None if variant == "full" else variant
    with ParallelEnv(cases[:workers], "state", state_version=3, ablation=ablation) as pool:
        for start in range(0, len(cases), workers):
            batch = cases[start:start+workers]
            for name, model in models.items():
                trace = Trace(model, "", len(batch))
                _, rows = collect(pool, trace, batch, evaluation=True, record_actions=True)
                for j, row in enumerate(rows):
                    yield dict(case=start+j, method=name, masks=trace.masks[j], **row)


def run(name, runs, workers=6, seed=7, repeats=3, skip=6):
    import torch

    if not 1 <= workers <= 20 or skip < 6:
        raise ValueError("Use 1 to 20 workers and reserve the first six radio blocks")
    torch.set_num_threads(1)
    config = settings(seed, repeats, skip)
    config.pop("references")
    paths = [ROOT/".dist"/"training"/safe_name(r) for r in runs]
    groups, sources, common = load_runs(paths, seed)
    cases = config["cases"]
    folder = ROOT/".dist"/"sweeps"/safe_name(name)
    folder.mkdir(parents=True)
    write_json(folder/"config.json", dict(config, sources=sources, workers=workers, training=common))
    print(f"{len(sources)} checkpoints, {len(cases)} cases, {len(sources)*len(cases)} missions", flush=True)
    for variant, models in groups.items():
        record(folder/f"{variant}.jsonl", replay(models, cases, workers, variant), len(models)*len(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("runs", nargs="+")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--skip", type=int, default=6)
    run(**vars(parser.parse_args()))
