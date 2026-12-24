"""Replay a validation patience rule on completed, fixed-step training runs."""
import argparse
import csv
import json
from pathlib import Path

from .ablation_report import step_endpoint
from .validation_report import compare, ranking_key


def select(history, patience, warmup_steps):
    """Keep the best seen so far. Count misses only after warmup."""
    if patience < 1 or warmup_steps < 0:
        raise ValueError("Invalid patience or warmup")
    best = None
    missed = 0
    for row in history:
        if best is None or ranking_key(row) < ranking_key(best):
            best, missed = row, 0
        elif row["step"] >= warmup_steps:
            missed += 1
        if missed >= patience:
            break
    if best is None:
        raise ValueError("Empty history")
    return best, row


def replay(folder, patience, warmup_steps):
    from .trainer import schedule

    cfg = json.loads((folder/"config.json").read_bytes())
    if cfg["resume"] is not None or not cfg.get("target_steps") or not cfg["eval_episodes"]:
        raise ValueError("Expected a complete fixed-step run with validation")
    end = step_endpoint(folder, cfg)
    expected = schedule("eval", cfg["config"]["seed"], 0, cfg["eval_episodes"])
    with (folder/"validation.jsonl").open(encoding="utf-8") as file:
        ranking = compare(map(json.loads, file), expected)
    history = sorted(ranking, key=lambda row: row["update"])
    with (folder/"metrics.jsonl").open(encoding="utf-8") as file:
        metrics = list(map(json.loads, file))
    updates = [*range(cfg["save_every"], len(metrics), cfg["save_every"]), len(metrics)]
    if [r["update"] for r in history] != updates:
        raise ValueError("Incomplete checkpoint history")
    for row in history:
        metric = metrics[row["update"]-1]
        if (metric.get("checkpoint") != row["checkpoint"]
                or not (folder/"checkpoints"/row["checkpoint"]).is_file()):
            raise ValueError("Mismatched validation and training history")
        row["step"] = metric["step"]
    best, last = select(history, patience, warmup_steps)
    result = dict(run=folder.name, patience=patience, warmup_steps=warmup_steps,
                  eval_count=len(expected), stop_update=last["update"], stop_steps=last["step"],
                  saved_steps=end["steps"]-last["step"])
    for label, row in (("early", best), ("selected", ranking[0]), ("final", history[-1])):
        for key in ("update", "successes", "total_on_site", "latency_s"):
            result[f"{label}_{key}"] = row[key]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--warmup-steps", type=int, default=250000)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = [replay(f, args.patience, args.warmup_steps) for f in args.folders]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("Saved steps", sum(row["saved_steps"] for row in rows))
