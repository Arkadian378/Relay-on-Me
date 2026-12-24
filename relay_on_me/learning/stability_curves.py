"""Reconstruct the original training and validation history of every replayed run."""
import argparse
import json
from statistics import mean

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from .ablation_sweep import validate_sources
from .evaluate import write_json
from .stability_report import write_rows
from .validation_report import compare


def points(metrics, validations, cases, selected, final, interval, target):
    ranked = compare(validations, cases)
    if not metrics or interval <= 0 or metrics[-1]["step"] < target:
        raise ValueError("Missing complete training history")
    if (ranked[0]["checkpoint"] != selected or metrics[-1].get("checkpoint") != final
            or any(r["step"] >= target for r in metrics[:-1])):
        raise ValueError("Selection or step endpoint changed")
    index = {r["checkpoint"]: r for r in ranked}
    saved = [r["checkpoint"] for r in metrics if r.get("checkpoint")]
    expected = [f"update-{i:06d}.pt" for i in range(1, len(metrics)+1)
                if i % interval == 0 or i == len(metrics)]
    if saved != expected or saved != [r["checkpoint"] for r in validations]:
        raise ValueError("Expected one ordered validation per saved checkpoint")
    result = []
    for entry in validations:
        name = entry["checkpoint"]
        row = index[name]
        update = row["update"]
        sample = metrics[update-1]
        if sample.get("checkpoint") != name:
            raise ValueError("Checkpoint does not match training update")
        window = metrics[max(0, update-interval):update]
        reports = entry["episodes"]
        coordination = [e["coordination"] for e in reports]
        result.append(dict(update=update, steps=sample["step"], selected=name == selected,
                           final=name == final, regular=update % interval == 0,
                           train_success=mean(r["success_rate"] for r in window),
                           train_reward=mean(r["reward"] for r in window),
                           train_critic_loss=mean(r["critic_loss"] for r in window),
                           successes=row["successes"], on_site=row["total_on_site"],
                           latency_s=row["latency_s"], coverage=row["coverage"],
                           support_steps=sum(c["support_steps"] for c in coordination),
                           plans=sum(c["crossing"] for c in coordination),
                           ready=sum(c["ready_s"] is not None for c in coordination),
                           arrivals=sum(c["arrived_s"] is not None for c in coordination),
                           warehouse_acks=next((e["acks"] for e in reports
                                                if e["spec"]["seed"] == 600002), None),
                           failed_maps=" ".join(map(str, row["failed_maps"]))))
    return result


def trend(rows):
    """Compare equal non-overlapping windows without double-counting a short final batch."""
    regular = [r for r in rows if r["regular"]]
    if len(regular) < 6:
        raise ValueError("Need at least six regularly spaced validations")
    first, last = regular[-6:-3], regular[-3:]
    result = {}
    for key, window in (("previous", first), ("late", last)):
        result[key] = dict(updates=[r["update"] for r in window],
                           **{field: mean(r[field] for r in window)
                              for field in ("successes", "train_success", "train_reward", "train_critic_loss",
                                            "on_site", "coverage", "support_steps", "ready", "arrivals")})
    return result


def curves(name, root=ROOT/".dist"):
    from .trainer import schedule

    folder = root/"sweeps"/safe_name(name)
    cfg = json.loads((folder/"config.json").read_bytes())
    sources = cfg["sources"]
    labels, _ = validate_sources(sources)
    cases = schedule("eval", cfg["seed"], 0, 20)
    rows, trends = [], {}
    for src in sources.values():
        if "selected" not in src["roles"]:
            continue
        variant, seed = src["variant"], src["init_seed"]
        final = sources[labels[variant, seed, "final"]]
        path = root/"training"/safe_name(src["run"])
        def read(file):
            with (path/file).open(encoding="utf-8") as stream:
                return list(map(json.loads, stream))
        series = points(read("metrics.jsonl"), read("validation.jsonl"), cases,
                        src["file"], final["file"], cfg["training"]["save_every"],
                        cfg["training"]["target_steps"])
        for endpoint in (src, final):
            if not any(r["steps"] == endpoint["steps"] and r["update"] == endpoint["update"]
                       for r in series):
                raise ValueError("Replayed weights differ from recorded step counts")
        trends[src["run"]] = trend(series)
        rows.extend(dict(variant=variant, init_seed=seed, **r) for r in series)
    write_rows(folder/"curves.csv", rows)
    write_json(folder/"trends.json", trends)
    print(f"{len(trends)} runs, {len(rows)} validations")
    return rows, trends


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    curves(parser.parse_args().name)
