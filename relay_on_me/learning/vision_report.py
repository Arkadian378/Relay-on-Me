"""Audit matched Vision and State v3 replays, including incomplete missions."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean

from relay_on_me import ROOT
from relay_on_me.inspection02.mission import DEADLINE
from relay_on_me.inspection02.scout_rules import ADVANCE, CAPTURE, HOLD, RETURN
from .cooperation import panel
from .cooperation_report import stats
from .decision_audit import audit
from .evaluate import digest, write_json
from .report import average, paired
from .stability_report import write_rows
from .sweep_report import assemble
from .vision_sweep import MODES, SEEDS


def verify(folder):
    cfg = json.loads((folder/"config.json").read_bytes())
    if (cfg["seed"] != 7 or cfg["skip"] < 18
            or cfg["cases"] != panel(7, cfg["repeats"], cfg["skip"])):
        raise ValueError("Unexpected evaluation panel")
    for mode in MODES:
        for seed in SEEDS:
            src = cfg["sources"][f"{mode}-{seed}"]
            run = f"{mode}3-500k-{seed}"
            name = f"update-{src['update']:06d}.pt"
            path = ROOT/".dist"/"training"/run
            saved = json.loads((path/"validation-summary.json").read_bytes())
            if (src["run"] != run or src["file"] != name or saved["selected"] != name
                    or digest(path/"checkpoints"/name) != src["sha256"]):
                raise ValueError("Selected weights changed")
    return cfg


def idle_option(row, t):
    """Reconstruct the ACK status at the start of decision t from recorded events."""
    events = [e for e in row["events"].values() if e["capture"] < t]
    return (len(events) < 3 and all(e.get("confirmed", math.inf) <= t for e in events)
            and bool(row["masks"][t][0] & ((1 << ADVANCE) | (1 << CAPTURE))))


def details(row, *, version=3):
    values = audit(row, version)
    samples = row["telemetry"]
    if not samples or len(samples) != row["steps"]:
        raise ValueError("Incomplete pose trace")
    mode, seed = row["method"].split("-")
    for role in ("scout", "relay"):
        errors = [s[role+"_error_m"] for s in samples]
        if (any(not math.isfinite(x) or x < 0 for x in errors)
                or (mode == "state" and max(errors) > 1e-5)):
            raise ValueError("Invalid position error")
        values[role+"_max_error_m"] = max(errors)
    actions = [a for a, _ in row["actions"]]
    events = row["events"]
    failed = actions.count(CAPTURE) - len(events)
    if failed < 0 or any(actions[int(e["capture"])] != CAPTURE for e in events.values()):
        raise ValueError("Shutter actions disagree with captures")
    idle = [t for t, a in enumerate(actions) if a == HOLD and idle_option(row, t)]
    shutter = events.get("C", {}).get("capture")
    return dict(values, mode=mode, init_seed=int(seed), idle_choices=len(idle),
                first_idle_s=idle[0] if idle else None,
                return_before_C=sum(a == RETURN and (shutter is None or t < shutter)
                                    for t, a in enumerate(actions)),
                rejected_captures=failed, next_panel_m=samples[-1]["target_m"] if len(events)<3 else None,
                margin_C_s=None if shutter is None else DEADLINE-shutter)


def describe(rows):
    return dict(stats(rows), idle_choices=mean(r["idle_choices"] for r in rows),
                return_before_C=mean(r["return_before_C"] for r in rows),
                rejected_captures=sum(r["rejected_captures"] for r in rows),
                max_scout_error_m=max(r["scout_max_error_m"] for r in rows),
                max_relay_error_m=max(r["relay_max_error_m"] for r in rows),
                reached_C=sum(r["C_capture"] is not None for r in rows),
                margin_C_s=average(r["margin_C_s"] for r in rows if r["margin_C_s"] is not None))


def contrast(left, right):
    changed = []
    for a, b in zip(left, right, strict=True):
        keys = ("init_seed", "case", "map_seed", "radio_seed", "wall_db")
        if any(a[k] != b[k] for k in keys):
            raise ValueError("Unmatched cases")
        if (a["outcome"] == "success") != (b["outcome"] == "success"):
            changed.append(dict({k: a[k] for k in keys}, gained=a["outcome"] == "success"))
    times = [a["C_capture"]-b["C_capture"] for a,b in zip(left, right)
             if a["C_capture"] is not None and b["C_capture"] is not None]
    return dict(paired(left, right), shared_C=len(times), capture_delay_s=average(times),
                changed_cases=changed)


def summarize(cases, records):
    methods = [f"{mode}-{seed}" for mode in MODES for seed in SEEDS]
    cells = assemble(cases, records, methods=methods, extra=details)
    groups = {mode: [r for seed in SEEDS for r in cells[f"{mode}-{seed}"]] for mode in MODES}

    def compare(vision, state):
        return dict(vision=describe(vision), state=describe(state),
                    delta=dict(contrast(vision, state), left="vision", right="state"))

    result = dict(overall=compare(**groups))
    for key in ("init_seed", "family", "map_seed", "wall_db", "repeat"):
        result["by_"+key] = {
            str(v): compare(**{mode: [r for r in rows if r[key] == v] for mode, rows in groups.items()})
            for v in sorted({r[key] for r in groups["vision"]})}
    return result, [r for group in groups.values() for r in group]


def report(folder):
    cfg = verify(folder)

    def records():
        for mode in MODES:
            with (folder/f"{mode}.jsonl").open(encoding="utf-8") as file:
                for row in map(json.loads, file):
                    if not row["method"].startswith(mode+"-"):
                        raise ValueError("Wrong sensor mode")
                    yield row

    summary, rows = summarize(cfg["cases"], records())
    write_rows(folder/"missions.csv", rows)
    write_json(folder/"summary.json", summary)
    for mode in MODES:
        data = summary["overall"][mode]
        print(mode, data["successes"], data["count"], data["timeout_stages"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
