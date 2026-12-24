"""Replicate the late State v3 learning rate experiment on matched initializations."""
import argparse
import json
from pathlib import Path

from relay_on_me import ROOT
from .ablation_sweep import replay
from .cooperation import record, settings
from .cooperation_report import stats
from .decision_audit import audit
from .evaluate import write_json
from .report import paired
from .schedule_sweep import load_models
from .stability_report import write_rows
from .sweep_report import assemble

ARMS = ("start", "constant", "lr")
PILOT = 42
SEEDS = (7, PILOT, 123)


def verify(training):
    """Match the pilot's update budget and target rate, allowing variable episode lengths."""
    common = None
    for seed in SEEDS:
        run = training[seed]
        cfg = run["config"].copy()
        results = run["results"]
        if (cfg.pop("init_seed") != seed or cfg["seed"] != 7 or cfg["lr"] != .0003
                or cfg["entropy"] != .01 or run["training_episodes"] != 300
                or results["lr"]["schedule"]["lr_end"] != .00006
                or any(results[arm]["count"] != 20 for arm in ARMS)
                or [results[arm]["update"] for arm in ARMS] != [450, 500, 500]
                or (common is not None and cfg != common)):
            raise ValueError(f"Unmatched training protocol for seed {seed}")
        common = cfg


def contrast(groups, reference):
    left, right = groups["lr"], groups[reference]
    changes = []
    for a, b in zip(left, right, strict=True):
        identity = ("init_seed", "case", "map_seed", "radio_seed", "wall_db")
        if any(a[k] != b[k] for k in identity):
            raise ValueError("Unmatched learning rate comparison")
        win = a["outcome"] == "success"
        if win != (b["outcome"] == "success"):
            changes.append(dict({k: a[k] for k in identity}, gained=win))
    return dict(paired(left, right), left="lr", right=reference, changed_cases=changes)


def summarize(cases, records):
    labels = {f"{arm}-{seed}": (arm, seed) for seed in SEEDS for arm in ARMS}

    def details(row):
        arm, seed = labels[row["method"]]
        return dict(audit(row, 3), arm=arm, init_seed=seed)

    cells = assemble(cases, records, methods=labels, extra=details)

    def group(seeds):
        groups = {arm: [r for s in seeds for r in cells[f"{arm}-{s}"]] for arm in ARMS}
        return dict(seeds=list(seeds), methods={k: stats(rows) for k, rows in groups.items()},
                    pairs=[contrast(groups, ref) for ref in ("constant", "start")])

    summary = dict(by_seed={str(seed): group([seed]) for seed in SEEDS},
                   replication=group([s for s in SEEDS if s != PILOT]), pooled=group(SEEDS))
    return summary, [r for rows in cells.values() for r in rows]


def run(out, workers=6, skip=15, repeats=3):
    import torch

    if not 1 <= workers <= 20 or skip < 15:
        raise ValueError("Use 1 to 20 workers and reserve the first fifteen radio blocks")
    torch.set_num_threads(1)
    root = ROOT/".dist"/"training"
    models, training = {}, {}
    for seed in SEEDS:
        checkpoint = root/f"state3-500k-{seed}"/"checkpoints"/"update-000450.pt"
        training[seed], arms = load_models(checkpoint, root/f"state3-schedule-lr-{seed}")
        for arm in ARMS:
            models[f"{arm}-{seed}"] = arms[arm]
    verify(training)
    info = settings(7, repeats, skip)
    info.pop("references")
    cases = info["cases"]
    out.mkdir(parents=True, exist_ok=False)
    write_json(out/"config.json", dict(info, training=training, workers=workers, pilot=PILOT))
    raw = out/"missions.jsonl"
    record(raw, replay(models, cases, workers, "full"), len(models)*len(cases))
    with raw.open(encoding="utf-8") as file:
        summary, rows = summarize(cases, map(json.loads, file))
    write_rows(out/"missions.csv", rows)
    write_json(out/"summary.json", summary)
    for key in ("replication", "pooled"):
        for arm, row in summary[key]["methods"].items():
            print(key, arm, row["successes"], row["count"], row["total_on_site"], row["arrived"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--skip", type=int, default=15)
    run(**vars(parser.parse_args()))
