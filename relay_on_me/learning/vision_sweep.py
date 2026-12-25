"""Replay selected Vision and State v3 policies on the same development cases."""
import argparse
import json
import math
from pathlib import Path

from relay_on_me import ROOT
from relay_on_me.inspection02.parallel import ParallelEnv
from .ablation_report import step_endpoint
from .cooperation import record, settings
from .cooperation_policies import Trace
from .evaluate import policies, write_json
from .validation_report import compare

MODES = ("vision", "state")
SEEDS = (7, 42, 123, 456, 789)


def load_selected(mode, seed, expected, *, version=3):
    folder = ROOT/".dist"/"training"/f"{mode}{version}-500k-{seed}"
    run = json.loads((folder/"config.json").read_bytes())
    cfg = run["config"]
    if (cfg["mode"] != mode or cfg["state_version"] != version or cfg["ablation"]
            or cfg["init_seed"] != seed or cfg["seed"] != 7 or run["resume"]
            or run.get("annealing") or run["target_steps"] != 500000 or run["eval_episodes"] != 20):
        raise ValueError(f"Unexpected training settings in {folder}")
    endpoint = step_endpoint(folder, run)
    with (folder/"validation.jsonl").open(encoding="utf-8") as file:
        winner = compare(map(json.loads, file), expected)[0]
    saved = json.loads((folder/"validation-summary.json").read_bytes())
    if winner["checkpoint"] != saved["selected"] or saved["cases"] != expected:
        raise ValueError(f"Selection changed in {folder}")
    models, sources = policies([folder/"checkpoints"/winner["checkpoint"]])
    key = next(reversed(models))
    model = models[key]
    if (model.mode != mode or model.state_version != version or model.ablation
            or sources["initial"]["init_seed"] != seed or sources["initial"]["seed"] != 7
            or sources[key]["update"] != winner["update"]):
        raise ValueError(f"Checkpoint mismatch in {folder}")
    return model, dict(sources[key], run=folder.name, config=cfg, endpoint=endpoint,
                       validation_successes=winner["successes"])


def telemetry(views, state):
    """Log pose error after action selection. The critic vector never enters model.act."""
    # Local XY features use the same origin and 16 m scale as the critic.
    scout, relay = (views[role].observation for role in ("Scout", "Relay"))
    if (len(scout), len(relay), len(state)) != (50, 70, 135):
        raise ValueError("Expected v3 observations")
    panel = int(sum(scout[34:37]))
    i = 28 + 2*panel
    return dict(scout_error_m=16*math.dist(scout[2:4], state[2:4]),
                relay_error_m=16*math.dist(relay[2:4], state[56:58]),
                target_m=16*math.hypot(*state[i:i+2]) if panel < 3 else None,
                estimate_m=16*math.hypot(*scout[i:i+2]) if panel < 3 else None)


class MissionTrace(Trace):
    def __init__(self, model, pool, count):
        super().__init__(model, "", count)
        self.pool = pool
        self.samples = [[] for _ in range(count)]

    def act(self, observations, *, deterministic):
        result = super().act(observations, deterministic=deterministic)
        for i, views in observations.items():
            self.samples[i].append(telemetry(views, self.pool.states[i]))
        return result


def episodes(mode, models, cases, workers, trace_factory=MissionTrace):
    from .trainer import collect

    version = next(iter(models.values())).state_version
    if any(m.mode != mode or m.state_version != version or m.ablation for m in models.values()):
        raise ValueError("Expected one unablated decision interface per worker pool")
    with ParallelEnv(cases[:workers], mode, state_version=version) as pool:
        for start in range(0, len(cases), workers):
            batch = cases[start:start+workers]
            for name, model in models.items():
                trace = trace_factory(model, pool, len(batch))
                _, rows = collect(pool, trace, batch, evaluation=True, record_actions=True)
                for j, row in enumerate(rows):
                    yield dict(case=start+j, method=name, masks=trace.masks[j],
                               telemetry=trace.samples[j], **row)


def run(out, workers=6, skip=18, repeats=3, vision_device="cuda"):
    import torch
    from .trainer import schedule

    if not 1 <= workers <= 20 or skip < 18:
        raise ValueError("Use 1 to 20 workers and reserve the first eighteen radio blocks")
    torch.set_num_threads(1)
    cfg = settings(7, repeats, skip)
    cfg.pop("references")
    expected = schedule("eval", 7, 0, 20)
    models = {mode: {} for mode in MODES}
    sources = {}
    common = None
    for mode in MODES:
        for seed in SEEDS:
            model, source = load_selected(mode, seed, expected)
            params = {k: v for k, v in source["config"].items() if k not in ("mode", "init_seed")}
            if common is not None and params != common:
                raise ValueError("Different training configurations")
            common = params
            name = f"{mode}-{seed}"
            sources[name] = dict(source, device=vision_device if mode == "vision" else "cpu")
            models[mode][name] = model.to(sources[name]["device"])
    out.mkdir(parents=True, exist_ok=False)
    write_json(out/"config.json", dict(cfg, workers=workers, sources=sources))
    cases = cfg["cases"]
    for mode in MODES:
        record(out/f"{mode}.jsonl", episodes(mode, models[mode], cases, workers), len(SEEDS)*len(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--skip", type=int, default=18)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--vision-device", choices=("cpu", "cuda"), default="cuda")
    run(**vars(parser.parse_args()))
