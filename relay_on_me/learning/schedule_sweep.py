"""Replay the starting weights and all three continuations on fresh eval radio seeds."""
import argparse
import json
from pathlib import Path

from .ablation_sweep import replay
from .cooperation import record, settings
from .cooperation_report import difference, stats
from .decision_audit import audit
from .evaluate import policies, write_json
from .schedule_report import report
from .stability_report import write_rows
from .sweep_report import assemble

ARMS = ("start", "constant", "lr", "entropy")


def summarize(cases, records):
    cells = assemble(cases, records, methods=ARMS, extra=lambda row: audit(row, 3))
    pairs = [difference(cells[key], cells["constant"]) for key in ("start", "lr", "entropy")]
    return dict(methods={k: stats(rows) for k, rows in cells.items()}, pairs=pairs), cells


def load_models(checkpoint, lr, entropy=None):
    """Return only the models whose recorded continuations passed the branch audit."""
    training = report(checkpoint, lr, entropy)
    cfg = training["config"]
    if cfg["mode"] != "state" or cfg["ablation"] or cfg["state_version"] != 3:
        raise ValueError("Expected unablated State v3 checkpoints")
    models = {}
    folders = dict(start=checkpoint.parent, constant=checkpoint.parent, lr=lr/"checkpoints")
    if entropy is not None:
        folders["entropy"] = entropy/"checkpoints"
    for arm, folder in folders.items():
        source = training["results"][arm]
        loaded, sources = policies([folder/source["checkpoint"]])
        key = next(reversed(loaded))
        model = loaded[key]
        if (sources[key]["sha256"] != source["sha256"] or sources[key]["steps"] != source["steps"]
                or key+".pt" != source["checkpoint"] or model.mode != cfg["mode"]
                or model.state_version != 3 or model.ablation or sources["initial"]["seed"] != cfg["seed"]
                or sources["initial"].get("init_seed") != cfg["init_seed"]):
            raise ValueError("Schedule checkpoint mismatch")
        models[arm] = model
    return training, models


def run(checkpoint, lr, entropy, out, workers=6, repeats=3, skip=12):
    import torch

    if not 1 <= workers <= 20 or skip < 12:
        raise ValueError("Use 1 to 20 workers and reserve the first twelve radio blocks")
    torch.set_num_threads(1)
    training, models = load_models(checkpoint, lr, entropy)
    info = settings(training["config"]["seed"], repeats, skip)
    info.pop("references")
    out.mkdir(parents=True, exist_ok=False)
    write_json(out/"config.json", dict(info, training=training, workers=workers))
    cases = info["cases"]
    raw = out/"missions.jsonl"
    record(raw, replay(models, cases, workers, "full"), len(ARMS)*len(cases))
    with raw.open(encoding="utf-8") as file:
        summary, cells = summarize(cases, map(json.loads, file))
    write_rows(out/"missions.csv", [row for rows in cells.values() for row in rows])
    write_json(out/"summary.json", summary)
    for key, row in summary["methods"].items():
        print(key, row["successes"], row["total_on_site"], row["ready"], row["arrived"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("checkpoint", "lr", "entropy", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--skip", type=int, default=12)
    run(**vars(parser.parse_args()))
