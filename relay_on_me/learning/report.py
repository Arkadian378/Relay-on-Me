"""Build paired mission statistics from complete evaluation logs. No model loading."""
import argparse
import csv
from itertools import takewhile
import json
from pathlib import Path
from statistics import mean

from relay_on_me.inspection02.mission import DEADLINE, METHODS
from .evaluate import write_json


def average(values):
    values = list(values)
    return mean(values) if values else None


def flatten(row, *, validation=False):
    spec, events, radio = row["spec"], row["events"], row["spec"]["radio"]
    link = row["coverage"]
    confirmed = [e for e in events.values() if "confirmed" in e]
    outcome = row["outcome"]
    if (outcome not in ("timeout", "success", "collision")
            or row["acks"] != len(confirmed) or not set(events) <= set("ABC")
            or (outcome == "success" and len(confirmed) != 3)
            or (outcome == "timeout" and row["elapsed_s"] != DEADLINE)
            or not 0 < row["elapsed_s"] <= DEADLINE
            or len({e["sha256"] for e in events.values()}) != len(events)):
        raise ValueError("Inconsistent terminal mission or duplicate photo")
    # Trainer validation records contain events but omit the action trajectory.
    holds = None
    if not validation:
        actions = row["actions"]
        if row["method"].endswith("-parked") and any(b for a, b in actions):
            raise ValueError("Parked Relay received a non-hold action")
        holds = sum(1 for _ in takewhile(lambda pair: pair[0] == 0, reversed(actions)))
    # Classify the unfinished milestone without inferring the cause of the timeout.
    stage = None
    if outcome == "timeout":
        if len(events) < 3:
            stage = "capture"
        elif any("received" not in e for e in events.values()):
            stage = "delivery"
        else:
            stage = "ack"
    result = dict(case=row["case"], method=row["method"], family=spec["family"],
                  shape=spec["shape"], map_seed=spec["seed"], radio_seed=radio["seed"],
                  wall_db=radio["wall_db"], departure=row.get("departure", "adaptive"),
                  outcome=outcome, timeout_stage=stage, final_scout_hold_steps=holds,
                  elapsed_s=row["elapsed_s"], reward=row["reward"],
                  captured=len(events), acks=len(confirmed),
                  on_site=sum(e["ack_at_panel"] for e in confirmed),
                  latency_s=average(e["latency_s"] for e in confirmed),
                  scout_m=row["distance_m"]["Scout"], relay_m=row["distance_m"]["Relay"],
                  coverage=link["above_threshold_fraction"], weak_s=link["below_threshold_s"],
                  longest_weak_s=link["longest_below_threshold_s"])
    for panel in "ABC":
        for key in ("capture", "received", "confirmed", "latency_s", "ack_at_panel"):
            result[f"{panel}_{key}"] = events.get(panel, {}).get(key)
    return result


def matrix(config, rows):
    """Match the full layout and radio profile. Never drop a failed or missing pair."""
    cases = config["cases"]
    methods = [*config["methods"], *METHODS]
    if (not cases or len(set(methods)) != len(methods)
            or len({s["seed"] for s in cases}) != len(cases)
            or any(s["version"] != 2 or s["split"] != "eval" for s in cases)):
        raise ValueError("Invalid V2 evaluation matrix")
    cells = {method: [None] * len(cases) for method in methods}
    for row in rows:
        i, method = row["case"], row["method"]
        if (type(i) is not int or not 0 <= i < len(cases) or method not in cells
                or cases[i] != row["spec"] or cells[method][i] is not None):
            raise ValueError(f"Duplicate or mismatched mission {method} / {i}")
        cells[method][i] = flatten(row)
    for name, group in cells.items():
        if None in group:
            raise ValueError(f"Missing mission {name} / {group.index(None)}")
    return cells


def aggregate(rows):
    wins = [r for r in rows if r["outcome"] == "success"]
    latencies = [r[p+"_latency_s"] for r in rows for p in "ABC" if r[p+"_latency_s"] is not None]
    means = {k:mean(r[k] for r in rows) for k in (
        "captured", "acks", "on_site", "coverage", "weak_s", "longest_weak_s", "scout_m",
        "relay_m", "reward")}
    return dict(count=len(rows), successes=len(wins), success_rate=len(wins)/len(rows),
                timeouts=sum(r["outcome"] == "timeout" for r in rows),
                timeout_stages={stage:sum(r["timeout_stage"] == stage for r in rows)
                                for stage in ("capture", "delivery", "ack")},
                collisions=sum(r["outcome"] == "collision" for r in rows),
                total_acks=len(latencies), total_on_site=sum(r["on_site"] for r in rows),
                latency_s=average(latencies), time_s=average(r["elapsed_s"] for r in wins),
                worst_weak_s=max(r["longest_weak_s"] for r in rows), **means)


def paired(left, right):
    """Left minus right. Restrict time and latency to jointly observed endpoints."""
    gains, losses, times, latencies = [], [], [], []
    for a, b in zip(left, right, strict=True):
        win_a, win_b = a["outcome"] == "success", b["outcome"] == "success"
        if win_a and win_b:
            times.append(a["elapsed_s"] - b["elapsed_s"])
        elif win_a != win_b:
            (gains if win_a else losses).append(a["map_seed"])
        for panel in "ABC":
            key = panel+"_latency_s"
            if a[key] is not None and b[key] is not None:
                latencies.append(a[key] - b[key])
    return dict(left=left[0]["method"], right=right[0]["method"], count=len(left),
                gained=gains, lost=losses, both_success=len(times),
                both_failed=len(left)-len(gains)-len(losses)-len(times),
                success_pp=100*(len(gains)-len(losses))/len(left), time_s=average(times),
                shared_acks=len(latencies), latency_s=average(latencies),
                **{k:mean(a[k]-b[k] for a,b in zip(left,right)) for k in
                   ("acks", "on_site", "coverage", "weak_s", "longest_weak_s", "scout_m", "relay_m")})


def summarize(cells):
    pairs = []
    for method, rows in cells.items():
        if method+"-parked" in cells:
            targets = [method+"-parked", *METHODS]
            if method != "initial":
                targets.append("initial")
            pairs.extend(paired(rows, cells[name]) for name in targets)
    return dict(methods={k:aggregate(v) for k,v in cells.items()}, pairs=pairs)


def report(folder):
    config = json.loads((folder / "config.json").read_bytes())

    def episodes():
        for filename in ("episodes.jsonl", "references.jsonl"):
            with (folder / filename).open(encoding="utf-8") as stream:
                for line in stream:
                    yield json.loads(line)

    cells = matrix(config, episodes())
    result = dict(version=1, mode=config["mode"], seed=config["seed"],
                  missions=sum(map(len, cells.values())), overall=summarize(cells))
    for key in ("family", "wall_db"):
        values = sorted({r[key] for r in cells["initial"]})
        result["by_"+key] = {str(v): summarize({n:[r for r in group if r[key] == v]
                             for n, group in cells.items()}) for v in values}
    with (folder / "missions.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=cells["initial"][0].keys())
        writer.writeheader()
        for group in cells.values():
            writer.writerows(group)
    write_json(folder / "summary.json", result)
    for name, row in result["overall"]["methods"].items():
        print(f"{name:22s} {row['successes']:2}/{row['count']} | "
              f"{row['total_acks']} ACKs | {row['total_on_site']} on site | "
              f"{row['relay_m']:.2f} m mean Relay travel")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
