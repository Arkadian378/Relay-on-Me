"""Replay selected State policies twice per eval case, varying only wall loss."""
import argparse
import hashlib
import json

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from relay_on_me.inspection02.environments import build
from .ablation_sweep import load_runs, replay
from .cooperation import record, settings
from .evaluate import write_json

LOSSES = (12, 38)


def paired_cases(base):
    """Keep 20-map repeat blocks together within each attenuation."""
    if not base or len(base) % 20 or len({s["radio"]["seed"] for s in base}) != len(base):
        raise ValueError("Expected complete blocks with distinct radio seeds")
    maps = [s["seed"] for s in base[:20]]
    if len(set(maps)) != 20 or any(s["version"] != 2 or s["split"] != "eval"
                                   or s["seed"] != maps[i % 20] for i, s in enumerate(base)):
        raise ValueError("Expected the same ordered V2 eval maps")
    return [dict(s, radio=dict(s["radio"], wall_db=db)) for db in LOSSES for s in base]


def geometry_check(cases):
    """Audit the regenerated physical layout independently of channel calibration."""
    hashes = {}
    for spec in cases:
        layout = build(spec)
        physical = {k: v for k, v in layout.spec.items() if k != "radio"}
        digest = hashlib.sha256(json.dumps(physical, sort_keys=True).encode()).hexdigest()
        if hashes.setdefault(str(spec["seed"]), digest) != digest:
            raise ValueError("Regenerated geometry changed between radio conditions")
        if layout.channel.wall_db != spec["radio"]["wall_db"]:
            raise ValueError("Unexpected wall loss")
    return hashes


def run(name, runs, workers=6, seed=7, repeats=3, skip=9):
    import torch

    if not 1 <= workers <= 20 or skip < 9:
        raise ValueError("Use 1 to 20 workers and reserve the first nine radio blocks")
    torch.set_num_threads(1)
    cfg = settings(seed, repeats, skip)
    cfg.pop("references")
    cfg["cases"] = cases = paired_cases(cfg["cases"])
    paths = [ROOT/".dist"/"training"/safe_name(r) for r in runs]
    groups, all_sources, common = load_runs(paths, seed)
    sources = {k: v for k, v in all_sources.items() if "selected" in v["roles"]}
    folder = ROOT/".dist"/"sweeps"/safe_name(name)
    folder.mkdir(parents=True)
    write_json(folder/"config.json", dict(cfg, sources=sources, workers=workers, training=common,
                                          geometry=geometry_check(cases)))
    print(f"{len(sources)} selected models, {len(cases)} cases, {len(sources)*len(cases)} missions",
          flush=True)
    for variant, group in groups.items():
        models = {k: m for k, m in group.items() if k in sources}
        record(folder/f"{variant}.jsonl", replay(models, cases, workers, variant), len(models)*len(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("runs", nargs="+")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--skip", type=int, default=9)
    run(**vars(parser.parse_args()))
