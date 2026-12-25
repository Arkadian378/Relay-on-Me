"""Evaluate the selected Vision v4 models alongside the three frozen v3 controls."""
import argparse
from pathlib import Path

from .cooperation import panel, record, settings
from .evaluate import write_json
from .vision_confirm import check_panel
from .vision_idle import NoIdle
from .vision_report import verify
from .vision_sweep import MissionTrace, SEEDS, episodes, load_selected

# label, actor mode, environment version, decision wrapper
ARMS = (("vision4", "vision", 4, MissionTrace),
        ("vision3", "vision", 3, MissionTrace),
        ("corrected", "vision", 3, NoIdle),
        ("state3", "state", 3, MissionTrace))


def check_cases(cfg):
    if (cfg["seed"] != 7 or cfg["skip"] < 24 or cfg["repeats"] != 3
            or cfg["cases"] != panel(7, 3, cfg["skip"])):
        raise ValueError("Expected three fresh evaluation blocks after block 24")


def run(previous, out, skip=24):
    import torch
    from .trainer import schedule

    torch.set_num_threads(1)
    old = verify(previous)
    workers = old["workers"]
    cfg = dict(settings(7, 3, skip), workers=workers, sources={}, arms={})
    cfg.pop("references")
    check_cases(cfg)
    check_panel(old, cfg)
    expected = schedule("eval", 7, 0, 20)
    models = {}
    common = None
    for label, mode, version, wrapper in ARMS:
        key = f"{mode}{version}"
        cfg["arms"][label] = dict(group=key, override=wrapper is NoIdle)
        if key in models:
            continue
        models[key] = {}
        cfg["sources"][key] = {}
        for seed in SEEDS:
            name = f"{mode}-{seed}"
            model, source = load_selected(mode, seed, expected, version=version)
            source["device"] = old["sources"][name]["device"]
            if version == 3 and source != old["sources"][name]:
                raise ValueError(f"Changed v3 control {name}")
            params = {k: v for k, v in source["config"].items()
                      if k not in ("mode", "state_version", "init_seed")}
            if common is not None and params != common:
                raise ValueError("Different training configurations")
            common = params
            models[key][name] = model.to(source["device"])
            cfg["sources"][key][name] = source

    out.mkdir(parents=True, exist_ok=False)
    write_json(out/"config.json", cfg)
    cases = cfg["cases"]
    for label, mode, version, wrapper in ARMS:
        group = models[f"{mode}{version}"]
        rows = episodes(mode, group, cases, workers, trace_factory=wrapper)
        record(out/f"{label}.jsonl", rows, len(SEEDS)*len(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path, help="Archived Vision v3 and State v3 comparison")
    parser.add_argument("out", type=Path)
    parser.add_argument("--skip", type=int, default=24)
    run(**vars(parser.parse_args()))
