"""Audit one-factor schedule branches against their common fixed-rate continuation."""
import argparse
import json
from pathlib import Path

from .evaluate import digest, write_json
from .schedules import Annealing
from .validation_report import compare


def records(folder, name):
    with (folder/(name+".jsonl")).open(encoding="utf-8") as file:
        yield from map(json.loads, file)


def audit(control, branch, steps, config, schedule):
    """Require the same initial rollout and every subsequent training scenario in order."""
    if not control or len(branch) != len(control) or branch[0]["train"] != control[0]["train"]:
        raise ValueError("Mismatched first rollout or update count")
    for left, right in zip(control, branch):
        specs = [r["spec"] for r in left["train"]]
        if (len(specs) != config.workers or any(s["split"] != "train" for s in specs)
                or specs != [r["spec"] for r in right["train"]] or left["update"] != right["update"]):
            raise ValueError("Mismatched training scenarios")
        steps += sum(r["steps"] for r in right["train"])
        current = schedule.at(config, steps)
        if (right["lr"], right["entropy"]) != (current.lr, current.entropy):
            raise ValueError("Incorrect schedule in training log")
    return steps


def validation(folder, update, cases):
    name = f"update-{update:06d}.pt"
    entries = [r for r in records(folder, "validation") if r["checkpoint"] == name]
    row, = compare(entries, cases)
    events = [e["coordination"] for e in entries[0]["episodes"]]
    return dict(row, sha256=digest(folder/"checkpoints"/name),
                plans=sum(c["crossing"] for c in events),
                ready=sum(c["ready_s"] is not None for c in events),
                arrivals=sum(c["arrived_s"] is not None for c in events),
                support_steps=sum(c["support_steps"] for c in events))


def report(checkpoint, lr, entropy=None):
    """Audit the learning rate continuation, optionally alongside an entropy branch."""
    from .trainer import Config, schedule

    folder = checkpoint.parent.parent
    settings = json.loads((folder/"config.json").read_bytes())
    cfg = Config(**settings["config"])
    if settings.get("annealing") or settings["resume"] or cfg.state_version != 3:
        raise ValueError("Expected a fresh constant-rate v3 run")
    cases = schedule("eval", cfg.seed, 0, settings["eval_episodes"])
    start = int(checkpoint.stem.removeprefix("update-"))
    metrics = list(records(folder, "metrics"))
    initial = metrics[start-1]
    if initial.get("checkpoint") != checkpoint.name:
        raise ValueError("Unknown starting checkpoint")
    results = dict(start=dict(validation(folder, start, cases), steps=initial["step"]))
    end = None
    branches = {"lr": lr}
    if entropy is not None:
        branches["entropy"] = entropy
    for key, path in branches.items():
        run = json.loads((path/"config.json").read_bytes())
        decay = Annealing(**run["annealing"])
        if (any(run[k] != settings[k] for k in ("config", "device", "torch", "eval_episodes"))
                or Path(run["resume"]).resolve() != checkpoint.resolve()
                or decay.start != initial["step"] or getattr(decay, key+"_end") is None
                or (decay.lr_end is not None and decay.entropy_end is not None)):
            raise ValueError("Expected one schedule change from the same checkpoint")
        if end is None:
            end = start + run["updates"]
            control = [r for r in records(folder, "episodes") if start < r["update"] <= end]
            expected = schedule("train", cfg.seed, start*cfg.workers, run["updates"]*cfg.workers)
            if ([r["update"] for r in control] != list(range(start+1, end+1))
                    or [e["spec"] for r in control for e in r["train"]] != expected):
                raise ValueError("Incomplete constant-rate continuation")
            results["constant"] = dict(validation(folder, end, cases), steps=metrics[end-1]["step"])
        if start + run["updates"] != end or decay.end != metrics[end-1]["step"]:
            raise ValueError("Expected matching update counts and schedule intervals")
        branch = list(records(path, "episodes"))
        steps = audit(control, branch, initial["step"], cfg, decay)
        if list(records(path, "metrics"))[-1]["step"] != steps:
            raise ValueError("Inconsistent branch step count")
        results[key] = dict(validation(path, end, cases), steps=steps, schedule=run["annealing"],
                            lr=branch[-1]["lr"], entropy=branch[-1]["entropy"])
    return dict(config=settings["config"], training_episodes=len(control)*cfg.workers, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("checkpoint", "lr", "entropy", "out"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    data = report(args.checkpoint, args.lr, args.entropy)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.out, data)
    for label, row in data["results"].items():
        print(label, row["steps"], row["successes"], row["total_on_site"], row["arrivals"])
