"""Audit and compare matched State radio trials across repeated eval layouts."""
import argparse
import csv
from itertools import groupby
import json
from pathlib import Path
from statistics import mean

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from .evaluate import write_json
from .radio_sweep import scenarios
from .report import aggregate, flatten, paired

METRICS = ("idle_steps", "longest_idle", "switches", "repeated_switches")


def behavior(actions, events):
    """Count 1 Hz decisions. Reconstruct ACKs known just before each action."""
    idle = []
    direction = None
    switches = repeated = leg_changes = 0
    for t, (action, _) in enumerate(actions):
        photos = [e for e in events.values() if e["capture"] < t]
        pending = any(e.get("confirmed", float("inf")) > t for e in photos)
        idle.append(action == 0 and not pending and len(photos) < 3)
        if action == 2:
            direction = None
            leg_changes = 0
        elif action in (1, 3):
            if direction is not None and action != direction:
                switches += 1
                repeated += int(leg_changes > 0)
                leg_changes += 1
            direction = action
    return dict(idle_steps=sum(idle),
                longest_idle=max((len(list(g)) for flag, g in groupby(idle) if flag), default=0),
                switches=switches, repeated_switches=repeated)


def assemble(cases, records, *, methods=("baseline", "baseline-parked", "candidate", "candidate-parked", "return"),
             extra=None):
    cells = {method:[None]*len(cases) for method in methods}
    for row in records:
        i, method = row["case"], row["method"]
        if (type(i) is not int or not 0 <= i < len(cases) or method not in cells
                or cases[i] != row["spec"] or cells[method][i] is not None
                or len(row["actions"]) != row["steps"]):
            raise ValueError(f"Unmatched or duplicate mission {method} / {i}")
        metrics = behavior(row["actions"], row["events"])
        if extra is not None:
            metrics.update(extra(row))
        cells[method][i] = dict(flatten(row), repeat=1+i//20, **metrics)
    for method, group in cells.items():
        if None in group:
            raise ValueError(f"Missing mission {method} / {group.index(None)}")
    return cells


def summarize(cells):
    stats = {}
    for method, rows in cells.items():
        stats[method] = aggregate(rows)
        stats[method].pop("reward")  # Training objectives differ across versions.
        stats[method].update({k:mean(r[k] for r in rows) for k in METRICS})
        stats[method]["worst_idle"] = max(r["longest_idle"] for r in rows)
    pairs = []
    for left, right in (("baseline", "baseline-parked"), ("candidate", "candidate-parked"),
                        ("candidate", "baseline"), ("candidate", "return"), ("baseline", "return")):
        a, b = cells[left], cells[right]
        delta = paired(a, b)
        delta.update({k:mean(x[k]-y[k] for x,y in zip(a,b)) for k in METRICS})
        delta["changed_cases"] = [
            dict(case=x["case"], map_seed=x["map_seed"], radio_seed=x["radio_seed"],
                 repeat=x["repeat"], gained=x["outcome"] == "success")
            for x,y in zip(a,b) if (x["outcome"] == "success") != (y["outcome"] == "success")]
        pairs.append(delta)
    return dict(methods=stats, pairs=pairs)


def report(name, root=ROOT / ".dist"):
    folder = root / "sweeps" / safe_name(name)
    config = json.loads((folder/"config.json").read_bytes())
    cases = config["cases"]
    if cases != scenarios(config["seed"], config["repeats"]):
        raise ValueError("Unexpected scenarios or radio seeds")
    sources = {}
    records = []
    for label in ("baseline", "candidate"):
        if not (folder/f"{label}.done").is_file():
            raise ValueError(f"Incomplete {label} run")
        sources[label] = json.loads((folder/f"{label}.json").read_bytes())
        allowed = {label, label+"-parked"}
        if label == "baseline":
            allowed.add("return")
        with (folder/f"{label}.jsonl").open(encoding="utf-8") as stream:
            for row in map(json.loads, stream):
                if row["method"] not in allowed:
                    raise ValueError("Unexpected method in phase")
                records.append(row)
    cells = assemble(cases, records)
    result = dict(version=1, mode="state", seed=config["seed"], repeats=config["repeats"],
                  sources=sources, missions=len(records), overall=summarize(cells))
    for k in ("repeat", "family", "wall_db"):
        values = sorted({r[k] for r in cells["baseline"]})
        result["by_"+k] = {str(v):summarize({m:[r for r in rows if r[k] == v]
                           for m,rows in cells.items()}) for v in values}
    output = root / "evaluations" / name
    # Keep ordinary evaluator campaigns protected from accidental name collisions.
    if output.exists() and not (output/"sweep.json").is_file():
        raise FileExistsError(output)
    output.mkdir(parents=True, exist_ok=True)
    write_json(output/"sweep.json", config)
    with (output/"missions.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=cells["baseline"][0].keys())
        writer.writeheader()
        for rows in cells.values():
            writer.writerows(rows)
    write_json(output/"summary.json", result)
    print(output)
    for label, stats in result["overall"]["methods"].items():
        print(f"{label:18} {stats['successes']}/{stats['count']} | {stats['total_acks']} ACKs | "
              f"{stats['total_on_site']} on site | {stats['idle_steps']:.2f} idle steps | "
              f"{stats['switches']:.2f} switches per mission")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    report(parser.parse_args().name)
