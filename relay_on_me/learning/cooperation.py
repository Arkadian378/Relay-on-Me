"""Freeze a repeated eval panel and run independent reference controllers."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from relay_on_me.inspection02.mission import DEADLINE, METHODS
from relay_on_me.inspection02.physics import WHEEL_TORQUE_NM
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import HZ
from .evaluate import digest, write_json
from .radio_sweep import scenarios
from .references import reference_episode

REFERENCES = (*METHODS, "recovery")


def panel(seed, repeats, skip):
    """Reserve earlier draws for the original sweep and scripted experiments."""
    if skip < 0 or repeats < 1:
        raise ValueError("Invalid radio sweep range")
    return scenarios(seed, skip + repeats)[20 * skip:]


def settings(seed, repeats, skip):
    import mujoco
    import torch

    scene = ARCHIVE if ARCHIVE.exists() else ROOT / ".dist" / "scene.zip"
    return dict(version=1, seed=seed, repeats=repeats, skip=skip,
                cases=panel(seed, repeats, skip), references=list(REFERENCES),
                scene_sha256=digest(scene), mujoco=mujoco.__version__,
                torch=str(torch.__version__), control_hz=HZ, decision_hz=1,
                deadline_s=DEADLINE, wheel_torque_nm=WHEEL_TORQUE_NM)


def reference(task):
    if task[2] == "recovery":
        from relay_on_me.diagnostics.state3_trials import trial
        row = trial(task)
        row["steps"] = len(row["actions"])
        return row
    return reference_episode(task)


def record(path, rows, expected):
    count = 0
    with path.open("x", encoding="utf-8") as stream:
        for count, row in enumerate(rows, 1):
            print(json.dumps(row, allow_nan=False), file=stream, flush=True)
            if count % 10 == 0 or count == expected:
                print(f"{path.stem} {count}/{expected}", flush=True)
    if count != expected:
        raise ValueError(f"Incomplete phase {path.stem}")


def run(name, *, seed=7, repeats=3, skip=3, workers=6):
    if not 1 <= workers <= 20:
        raise ValueError("Use 1 to 20 workers")
    config = settings(seed, repeats, skip)
    folder = ROOT / ".dist" / "sweeps" / safe_name(name)
    folder.mkdir(parents=True)
    write_json(folder/"config.json", config)
    tasks = [(i, s, m) for i, s in enumerate(config["cases"]) for m in REFERENCES]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        record(folder/"references.jsonl", pool.map(reference, tasks), len(tasks))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--skip", type=int, default=3, help="Previously used blocks of 20 eval streams")
    run(**vars(parser.parse_args()))
