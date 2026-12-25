"""Confirm the Vision v3 idle intervention on a fresh matched radio panel."""
import argparse
import json
from pathlib import Path

from .cooperation import record, settings
from .evaluate import write_json
from .stability_report import write_rows
from .vision_idle import NoIdle, summarize
from .vision_report import verify
from .vision_sweep import SEEDS, episodes, load_selected


def check_panel(previous, cfg):
    if (cfg["seed"] != previous["seed"] or cfg["skip"] < previous["skip"]+previous["repeats"]
            or cfg["skip"] < 21 or cfg["workers"] != previous["workers"]
            or any(cfg[k] != previous[k] for k in ("scene_sha256", "torch", "mujoco", "decision_hz",
                                                  "control_hz", "deadline_s", "wheel_torque_nm"))):
        raise ValueError("Expected new radio blocks with the original simulation settings")
    old = {s["radio"]["seed"] for s in previous["cases"]}
    new = {s["radio"]["seed"] for s in cfg["cases"]}
    if old & new or len(new) != len(cfg["cases"]):
        raise ValueError("Repeated radio streams")


def report(out, cases):
    def read(name):
        with (out/f"{name}.jsonl").open(encoding="utf-8") as file:
            return list(map(json.loads, file))

    original, changed = read("original"), read("no-idle")
    result, rows = summarize(cases, original, changed)
    write_rows(out/"no-idle.csv", rows)
    write_json(out/"summary.json", result)
    for arm in ("original", "intervention"):
        row = result["overall"][arm]
        print(arm, row["successes"], row["count"], row["timeout_stages"])


def run(previous, out, skip=21, repeats=3):
    import torch
    from .trainer import schedule

    torch.set_num_threads(1)
    old = verify(previous)
    workers = old["workers"]
    cfg = dict(settings(7, repeats, skip), workers=workers, sources={})
    cfg.pop("references")
    check_panel(old, cfg)
    expected = schedule("eval", 7, 0, 20)
    models = {}
    for seed in SEEDS:
        name = f"vision-{seed}"
        model, source = load_selected("vision", seed, expected)
        device = old["sources"][name]["device"]
        if dict(source, device=device) != old["sources"][name]:
            raise ValueError("Training source changed")
        cfg["sources"][name] = old["sources"][name]
        models[name] = model.to(device)
    cases = cfg["cases"]
    out.mkdir(parents=True, exist_ok=False)
    write_json(out/"config.json", cfg)
    for arm, options in (("original", {}), ("no-idle", dict(trace_factory=NoIdle))):
        record(out/f"{arm}.jsonl", episodes("vision", models, cases, workers, **options),
               len(cases)*len(models))
    report(out, cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--skip", type=int, default=21)
    parser.add_argument("--repeats", type=int, default=3)
    run(**vars(parser.parse_args()))
