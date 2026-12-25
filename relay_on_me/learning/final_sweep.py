"""Evaluate the ten frozen policies on test and OOD, outside the trainer."""
import argparse
import hashlib
import json
from pathlib import Path
import random

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import FAMILIES, manifest, radio_config
from relay_on_me.inspection02.mission import DEADLINE
from relay_on_me.inspection02.physics import WHEEL_TORQUE_NM
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import HZ
from .cooperation import record
from .evaluate import digest, policies, write_json
from .vision_sweep import episodes

PROTOCOL = Path(__file__).with_name("final_protocol.json")
SEEDS = (7, 42, 123, 456, 789)
ARMS = (("vision4", "vision", 4), ("state3", "state", 3))
SIZES = {"test": 30, "ood": 10}
DRAWS = 3


def panel():
    """Alternate attenuation on each map and balance each family in every draw."""
    rng = random.Random("relay-on-me/final-v1")
    cases = []
    used = set()
    for split in SIZES:
        layouts = [s for s in manifest(2) if s["split"] == split]
        for draw in range(DRAWS):
            for i, layout in enumerate(layouts):
                stream = rng.randrange(2**30, 2**31)
                while stream in used:
                    stream = rng.randrange(2**30, 2**31)
                used.add(stream)
                phase = (i + FAMILIES.index(layout["family"]) + draw) % 2
                radio = radio_config(dict(seed=stream, wall_db=(12, 38)[phase]))
                cases.append(dict(layout, radio=radio))
    return cases


def fingerprint(cases):
    data = json.dumps(cases, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def frozen():
    cfg = json.loads(PROTOCOL.read_bytes())
    cases = panel()
    if fingerprint(cases) != cfg["cases_sha256"]:
        raise ValueError("Held-out scenario manifest changed")
    return dict(cfg, cases=cases)


def checkpoint(arm, seed, source):
    name = f"update-{source['update']:06d}.pt"
    return ROOT/".dist"/"training"/f"{arm}-500k-{seed}"/"checkpoints"/name


def load(cfg):
    """Read the fixed files directly. Never select weights from held-out scores."""
    groups = {}
    for arm, mode, version in ARMS:
        group = groups[arm] = {}
        for seed in SEEDS:
            source = cfg["sources"][arm][str(seed)]
            path = checkpoint(arm, seed, source)
            if digest(path) != source["sha256"]:
                raise ValueError(f"Changed frozen weights for {arm} seed {seed}")
            models, meta = policies([path])
            key = next(reversed(models))
            model = models[key]
            if (model.mode != mode or model.state_version != version or model.ablation
                    or meta["initial"] != dict(mode=mode, seed=7, init_seed=seed)
                    or meta[key]["update"] != source["update"]
                    or meta[key]["sha256"] != source["sha256"]):
                raise ValueError(f"Checkpoint identity mismatch for {arm} seed {seed}")
            group[f"{mode}-{seed}"] = model.to(cfg["devices"][arm])
    return groups


def run(out):
    import mujoco
    import torch

    torch.set_num_threads(1)
    cfg = frozen()
    scene = ARCHIVE if ARCHIVE.exists() else ROOT/".dist"/"scene.zip"
    runtime = dict(torch=str(torch.__version__), mujoco=mujoco.__version__,
                   scene_sha256=digest(scene), decision_hz=1, control_hz=HZ,
                   deadline_s=DEADLINE, wheel_torque_nm=WHEEL_TORQUE_NM)
    if runtime != cfg["runtime"]:
        raise ValueError("Simulation settings differ from the frozen protocol")
    if out.exists():
        raise FileExistsError(out)
    groups = load(cfg)
    out.mkdir(parents=True, exist_ok=False)
    write_json(out/"config.json", cfg)
    for arm, mode, _ in ARMS:
        rows = episodes(mode, groups[arm], cfg["cases"], cfg["workers"])
        record(out/f"{arm}.jsonl", rows, len(SEEDS)*len(cfg["cases"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    run(parser.parse_args().out)
