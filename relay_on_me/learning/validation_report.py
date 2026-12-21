"""Rank saved policies using the trainer's matched eval episodes, without loading weights."""
import argparse
import csv
import json
from pathlib import Path
import re

from .evaluate import write_json
from .report import aggregate, flatten


def ranking_key(row):
    """Prefer mission completion, then on-site ACKs, lower latency and earlier updates."""
    latency = row["latency_s"]
    return (-row["successes"], -row["total_on_site"],
            latency if latency is not None else float("inf"), row["update"])


def compare(records, expected):
    if (not expected or any(s["split"] != "eval" or s["version"] != 2 for s in expected)
            or len({s["seed"] for s in expected}) != len(expected)):
        raise ValueError("Expected distinct V2 eval maps")
    results = {}
    for entry in records:
        name = entry["checkpoint"]
        match = re.fullmatch(r"update-(\d{6,})\.pt", name)
        if not match or name in results:
            raise ValueError("Invalid or duplicate checkpoint")
        episodes = entry["episodes"]
        if entry["count"] != len(expected) or [e["spec"] for e in episodes] != expected:
            raise ValueError(f"{name} has missing or mismatched validation scenarios")
        if any("coverage" not in e for e in episodes):
            raise ValueError("Legacy validation logs lack coverage. Run the paired evaluator instead.")
        rows = [flatten(dict(e, case=i, method=name), validation=True)
                for i, e in enumerate(episodes)]
        stats = aggregate(rows)
        if stats["success_rate"] != entry["success_rate"] or stats["acks"] != entry["acks"]:
            raise ValueError(f"{name} validation totals disagree with its episode records")
        results[name] = dict(checkpoint=name, update=int(match[1]), **stats,
                             failed_maps=[r["map_seed"] for r in rows if r["outcome"] != "success"])
    if not results:
        raise ValueError("No validation records")
    return sorted(results.values(), key=ranking_key)


def report(folder):
    from .trainer import schedule

    cfg = json.loads((folder / "config.json").read_bytes())
    seed = cfg["config"]["seed"]
    expected = schedule("eval", seed, 0, cfg["eval_episodes"])
    with (folder / "validation.jsonl").open(encoding="utf-8") as stream:
        ranked = compare((json.loads(line) for line in stream), expected)
    for row in ranked:
        if not (folder / "checkpoints" / row["checkpoint"]).is_file():
            raise ValueError(f"Missing weights for {row['checkpoint']}")
    result = dict(seed=seed, mode=cfg["config"]["mode"], cases=expected,
                  selected=ranked[0]["checkpoint"], ranking=ranked)
    write_json(folder / "validation-summary.json", result)
    fields = ("checkpoint", "count", "successes", "total_acks", "total_on_site", "latency_s",
              "time_s", "relay_m", "scout_m", "coverage", "timeouts", "collisions", "reward")
    with (folder / "validation-summary.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(ranked)
    for row in ranked:
        print(f"{row['checkpoint']} | {row['successes']}/{row['count']} | "
              f"{row['total_acks']} ACKs | {row['total_on_site']} on site | "
              f"{row['relay_m']:.2f} m mean Relay travel")
    print("Selected", result["selected"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Local training run with validation.jsonl")
    args = parser.parse_args()
    try:
        report(args.folder)
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
