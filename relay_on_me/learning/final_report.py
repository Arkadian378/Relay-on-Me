"""Audit the frozen test and OOD trajectories and report each split separately."""
import argparse
from collections import Counter
import json
from pathlib import Path

from relay_on_me.inspection02.scout_rules import HOLD
from .evaluate import digest, write_json
from .final_sweep import ARMS, SEEDS, SIZES, checkpoint, frozen
from .final_view import render
from .stability_report import write_rows
from .sweep_report import assemble
from .vision_report import contrast, describe, details, idle_option


def verify(cfg):
    if cfg != frozen():
        raise ValueError("Final protocol or cases changed")
    for arm, _, _ in ARMS:
        for seed in SEEDS:
            src = cfg["sources"][arm][str(seed)]
            if digest(checkpoint(arm, seed, src)) != src["sha256"]:
                raise ValueError(f"Changed checkpoint for {arm} seed {seed}")


def collect_rows(cases, records):
    # The development assembler assumes 20 layouts per repeat. Here the two
    # splits have different sizes, so derive the draw from each map's history.
    seen, draws = Counter(), []
    for case in cases:
        key = case["split"], case["seed"]
        seen[key] += 1
        draws.append(seen[key])

    groups = {}
    for arm, mode, version in ARMS:
        def extra(r):
            values = details(r, version=version)
            if version == 4 and any(mask & (1 << HOLD) and idle_option(r, t)
                                    for t, (mask, _) in enumerate(r["masks"])):
                raise ValueError("Optional idle still legal under v4")
            if r["outcome"] == "success" and set(r["events"]) != set("ABC"):
                raise ValueError("Incomplete successful mission")
            return dict(values, arm=arm, split=r["spec"]["split"])

        names = [f"{mode}-{seed}" for seed in SEEDS]
        cells = assemble(cases, records[arm], methods=names, extra=extra)
        groups[arm] = [row for name in names for row in cells[name]]
        for row in groups[arm]:
            row["repeat"] = draws[row["case"]]
    return groups


def compare(vision, state):
    delta = contrast(vision, state)
    return dict(methods=dict(vision4=describe(vision), state3=describe(state)),
                pairs=dict(vision4_vs_state3=dict(delta, left="vision4", right="state3")))


def summarize(groups):
    result = {}
    for split in SIZES:
        vision, state = ([r for r in groups[arm] if r["split"] == split] for arm in ("vision4", "state3"))
        summary = dict(overall=compare(vision, state))
        for field in ("init_seed", "map_seed", "family", "shape", "wall_db", "repeat"):
            summary["by_"+field] = {
                str(k): compare([r for r in vision if r[field] == k],
                                [r for r in state if r[field] == k])
                for k in sorted({r[field] for r in vision})}
        result[split] = summary
    return result


def report(folder):
    cfg = json.loads((folder/"config.json").read_bytes())
    verify(cfg)

    def read(arm):
        with (folder/f"{arm}.jsonl").open(encoding="utf-8") as file:
            yield from map(json.loads, file)

    groups = collect_rows(cfg["cases"], {arm: read(arm) for arm, _, _ in ARMS})
    summary = summarize(groups)
    rows = [r for group in groups.values() for r in group]
    write_rows(folder/"missions.csv", rows)
    write_json(folder/"summary.json", summary)
    (folder/"final.html").write_text(render(summary, rows), encoding="utf-8")
    for split, data in summary.items():
        for arm, m in data["overall"]["methods"].items():
            print(split, arm, m["successes"], m["count"], m["timeout_stages"], m["collisions"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
