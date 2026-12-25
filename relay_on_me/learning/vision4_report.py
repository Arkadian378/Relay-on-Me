"""Audit four matched controllers on the same development maps and radio draws."""
import argparse
import json
from pathlib import Path

from relay_on_me import ROOT
from relay_on_me.inspection02.scout_rules import HOLD
from .evaluate import digest, write_json
from .stability_report import write_rows
from .sweep_report import assemble
from .vision4_sweep import ARMS, check_cases
from .vision4_view import render
from .vision_idle import NoIdle, check_prefix
from .vision_report import contrast, describe, details, idle_option
from .vision_sweep import SEEDS

PAIRS = (("vision4", "vision3"), ("vision4", "corrected"), ("vision4", "state3"),
         ("corrected", "vision3"), ("corrected", "state3"), ("vision3", "state3"))


def verify(cfg):
    check_cases(cfg)
    for arm, mode, version, wrapper in ARMS:
        key = f"{mode}{version}"
        if cfg["arms"][arm] != dict(group=key, override=wrapper is NoIdle):
            raise ValueError(f"Incorrect controller for {arm}")
        for seed in SEEDS:
            src = cfg["sources"][key][f"{mode}-{seed}"]
            folder = ROOT/".dist"/"training"/f"{key}-500k-{seed}"
            saved = json.loads((folder/"validation-summary.json").read_bytes())
            name = f"update-{src['update']:06d}.pt"
            if (src["run"] != folder.name or src["file"] != name or saved["selected"] != name
                    or src["config"]["state_version"] != version
                    or src["config"]["init_seed"] != seed or src["config"]["mode"] != mode
                    or digest(folder/"checkpoints"/name) != src["sha256"]):
                raise ValueError(f"Changed checkpoint for {key} seed {seed}")


def summarize(cases, records):
    groups = {}
    base = {}
    for arm, mode, version, wrapper in ARMS:
        names = [f"{mode}-{s}" for s in SEEDS]

        def extra(r):
            values = details(r, version=version)
            key = r["method"], r["case"]
            if arm == "vision3":
                base[key] = r, values["first_idle_s"]
            elif wrapper is NoIdle:
                original, first = base[key]
                check_prefix(original, r, first)
                if values["idle_choices"]:
                    raise ValueError("Uncorrected optional hold")
            elif version == 4:
                for t, (mask, _) in enumerate(r["masks"]):
                    if mask & (1 << HOLD) and idle_option(r, t):
                        raise ValueError("Optional idle still legal under v4")
            return dict(values, arm=arm)

        cells = assemble(cases, records[arm], methods=names, extra=extra)
        groups[arm] = [row for name in names for row in cells[name]]

    def comparison(data):
        return dict(methods={arm: describe(rows) for arm, rows in data.items()},
                    pairs={f"{a}_vs_{b}": contrast(data[a], data[b]) for a, b in PAIRS})

    summary = dict(overall=comparison(groups),
                   corrected_missions=sum(first is not None for _, first in base.values()))
    for field in ("init_seed", "map_seed", "family", "wall_db", "repeat"):
        summary["by_"+field] = {
            str(k): comparison({arm: [r for r in rows if r[field] == k]
                                for arm, rows in groups.items()})
            for k in sorted({r[field] for r in groups["vision4"]})}
    return summary, [r for rows in groups.values() for r in rows]


def report(folder):
    cfg = json.loads((folder/"config.json").read_bytes())
    verify(cfg)

    def read(arm):
        with (folder/f"{arm}.jsonl").open(encoding="utf-8") as file:
            yield from map(json.loads, file)

    summary, rows = summarize(cfg["cases"], {arm: read(arm) for arm, *_ in ARMS})
    write_rows(folder/"missions.csv", rows)
    write_json(folder/"summary.json", summary)
    (folder/"comparison.html").write_text(render(summary, rows, cfg["skip"]), encoding="utf-8")
    for arm, data in summary["overall"]["methods"].items():
        print(arm, data["successes"], data["count"], data["timeout_stages"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
