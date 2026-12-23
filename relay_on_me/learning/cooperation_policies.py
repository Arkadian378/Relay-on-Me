"""Replay validation-selected State policies on a frozen cooperation panel."""
import argparse
from dataclasses import replace
import json

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from relay_on_me.inspection02.parallel import ParallelEnv
from relay_on_me.inspection02.state3 import SUPPORT
from .cooperation import record, settings
from .evaluate import policies, write_json

ARMS = ("", "-parked", "-restricted")


def restrict(view):
    """Block discretionary support while preserving mandatory controller actions."""
    mask = view.mask
    if not mask[SUPPORT] or mask.sum() == 1:
        return view
    allowed = mask.copy()
    allowed[SUPPORT] = False
    return replace(view, mask=allowed)


def bits(mask):
    return sum(1 << i for i, allowed in enumerate(mask) if allowed)


class Trace:
    """Record original decision masks before changing any permitted action."""
    def __init__(self, model, arm, count):
        self.model = model
        self.arm = arm
        self.masks = [[] for _ in range(count)]

    def train(self, training):
        if training:
            raise ValueError("Interventions are evaluation only")
        self.model.eval()

    def act(self, observations, *, deterministic):
        for i, views in observations.items():
            self.masks[i].append([bits(views[r].mask) for r in ("Scout", "Relay")])
        if self.arm == "-restricted":
            observations = {i: dict(v, Relay=restrict(v["Relay"])) for i, v in observations.items()}
        return self.model.act(observations, deterministic=deterministic)


def selected(folder, seed):
    report = json.loads((folder/"validation-summary.json").read_bytes())
    filename = safe_name(report["selected"])
    if (report["mode"] != "state" or report["seed"] != seed
            or report["ranking"][0]["checkpoint"] != filename or len(report["cases"]) != 20):
        raise ValueError(f"Expected a selected State checkpoint on the 20 eval maps in {folder}")
    models, sources = policies([folder/"checkpoints"/filename])
    key = next(reversed(models))
    model = models[key]
    original = sources["initial"]
    if (model.mode != "state" or model.ablation or original["seed"] != seed
            or key + ".pt" != filename):
        raise ValueError("Unexpected checkpoint configuration")
    init = original.get("init_seed", seed)
    label = f"v{model.state_version}-{init}"
    return label, model, dict(sources[key], run=folder.name, state_version=model.state_version,
                              init_seed=init)


def episodes(models, cases, workers, version):
    from .trainer import collect

    with ParallelEnv(cases[:workers], "state", state_version=version) as pool:
        for start in range(0, len(cases), workers):
            batch = cases[start:start+workers]
            for name, model in models.items():
                for arm in ARMS if version == 3 else ("",):
                    trace = Trace(model, arm, len(batch))
                    _, rows = collect(pool, trace, batch, evaluation=True,
                                      park_relay=arm == "-parked", record_actions=True)
                    for j, row in enumerate(rows):
                        yield dict(case=start+j, method=name+arm, masks=trace.masks[j], **row)


def run(name, runs, workers=6):
    import torch

    if not 1 <= workers <= 20:
        raise ValueError("Use 1 to 20 workers")
    torch.set_num_threads(1)
    folder = ROOT/".dist"/"sweeps"/safe_name(name)
    config = json.loads((folder/"config.json").read_bytes())
    if config != settings(config["seed"], config["repeats"], config["skip"]):
        raise ValueError("Simulation or radio panel changed")
    groups, sources = {}, {}
    for run_name in runs:
        path = ROOT/".dist"/"training"/safe_name(run_name)
        name, model, source = selected(path, config["seed"])
        if name in sources:
            raise ValueError(f"Duplicate version and initialization {name}")
        groups.setdefault(model.state_version, {})[name] = model
        sources[name] = source
    if set(groups) != {1, 2, 3}:
        raise ValueError("Supply State v1, v2 and v3 training runs")
    if (folder/"policies.json").exists():
        raise FileExistsError("Use a new campaign directory")
    write_json(folder/"policies.json", dict(sources=sources, workers=workers, arms=list(ARMS)))
    for version, models in groups.items():
        cases = config["cases"]
        count = len(cases) * len(models) * (len(ARMS) if version == 3 else 1)
        record(folder/f"v{version}.jsonl", episodes(models, cases, workers, version), count)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("runs", nargs="+", help="Training folder names with validation-summary.json")
    parser.add_argument("--workers", type=int, default=6)
    run(**vars(parser.parse_args()))
