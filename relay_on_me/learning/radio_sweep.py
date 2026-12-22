"""Compare State checkpoints in two phases on matched, fresh radio streams."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import random

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from relay_on_me.inspection02.mission import DEADLINE
from relay_on_me.inspection02.physics import WHEEL_TORQUE_NM
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import HZ
from .evaluate import digest, eval_cases, policies, policy_episodes, write_json
from .references import reference_episode


def scenarios(seed, repeats):
    """Keep the original eval geometry and attenuation. Exclude all trainer eval streams."""
    if not 1 <= repeats <= 100:
        raise ValueError("Expected 1 to 100 radio repetitions")
    original = eval_cases(seed, 20)
    used = {s["radio"]["seed"] for s in original}
    rng = random.Random(f"state-radio-sweep-v1/{seed}")
    cases = []
    for _ in range(repeats):
        for spec in original:
            stream = rng.randrange(2**30, 2**31)
            while stream in used:
                stream = rng.randrange(2**30, 2**31)
            used.add(stream)
            cases.append(dict(spec, radio=dict(spec["radio"], seed=stream)))
    return cases


def run(name, checkpoint, *, candidate=False, repeats=3, workers=6):
    import mujoco
    import torch

    if not 1 <= workers <= 20:
        raise ValueError("Expected 1 to 20 workers")
    torch.set_num_threads(1)
    models, sources = policies([checkpoint])
    key = next(reversed(models))
    if models[key].mode != "state":
        raise ValueError("Only State checkpoints are supported")
    seed = sources["initial"]["seed"]
    specs = scenarios(seed, repeats)
    scene = ARCHIVE if ARCHIVE.exists() else ROOT / ".dist" / "scene.zip"
    config = dict(version=1, seed=seed, repeats=repeats, cases=specs, scene_sha256=digest(scene),
                  mujoco=mujoco.__version__, torch=str(torch.__version__), control_hz=HZ,
                  decision_hz=1, deadline_s=DEADLINE, wheel_torque_nm=WHEEL_TORQUE_NM)
    folder = ROOT / ".dist" / "sweeps" / safe_name(name)
    if candidate:
        if json.loads((folder/"config.json").read_bytes()) != config:
            raise ValueError("Candidate needs the same simulator, seed and radio scenarios")
        if not (folder/"baseline.done").is_file():
            raise ValueError("Complete the baseline first")
    else:
        folder.mkdir(parents=True, exist_ok=False)
        write_json(folder/"config.json", config)
    label = "candidate" if candidate else "baseline"
    print(folder, label, flush=True)
    total = len(specs) * (2 if candidate else 3)
    with (folder/f"{label}.jsonl").open("x", encoding="utf-8") as out:
        write_json(folder/f"{label}.json", dict(sources[key], workers=workers, run=checkpoint.parent.parent.name,
                                               state_version=models[key].state_version,
                                               ablation=models[key].ablation,
                                               init_seed=sources["initial"].get("init_seed",seed)))
        count = 0

        def record(row):
            nonlocal count
            print(json.dumps(row, allow_nan=False), file=out, flush=True)
            count += 1
            if count % 10 == 0:
                print(f"{label} {count}/{total}", flush=True)

        for row in policy_episodes({label: models[key]}, specs, workers):
            record(row)
        if not candidate:
            tasks = [(i, s, "return") for i, s in enumerate(specs)]
            with ProcessPoolExecutor(max_workers=workers) as pool:
                for row in pool.map(reference_episode, tasks):
                    record(row)
        if count != total:
            raise RuntimeError("Incomplete campaign")
    (folder/f"{label}.done").touch(exist_ok=False)
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--candidate", action="store_true", help="Add a second policy to the baseline")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    try:
        run(**vars(args))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
