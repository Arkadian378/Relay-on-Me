"""Evaluate all five 1 Hz references against a saved MAPPO scenario manifest."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from relay_on_me import ROOT
from relay_on_me.diagnostics.validate_baselines import exercise, setup
from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.mission import DEADLINE, METHODS
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.physics import WHEEL_TORQUE_NM
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import HZ
from .evaluate import digest, eval_cases


def reference_episode(task):
    index, spec, method = task
    # Rule-based controllers use action masks from simulated pose and beacon history.
    # This stays a State reference even when compared to image-based actors.
    reference = dict(method=method, seed=spec["radio"]["seed"], depart_immediately=False)
    with MultiAgentEnv(build(spec), "state", setup=setup(method)) as env:
        result = exercise(env, reference)
        return dict(case=index, spec=spec, method=method, departure="return" if method == "return"
                    else "wait", actions=result["actions"], steps=len(result["actions"]),
                    elapsed_s=result["elapsed_s"], outcome=result["outcome"], acks=result["acks"],
                    events=result["events"], reward=result["team_reward"], distance_m=result["distance_m"],
                    coverage=env.coverage.summary())


def check_config(config):
    import mujoco

    cases = config["cases"]
    expected = eval_cases(config["seed"], len(cases))
    if cases != expected:
        raise ValueError("Expected the original V2 eval scenarios and radio seeds")
    scene = ARCHIVE if ARCHIVE.exists() else ROOT / ".dist" / "scene.zip"
    required = dict(version=1, decision_hz=1, control_hz=HZ, deadline_s=DEADLINE,
                    wheel_torque_nm=WHEEL_TORQUE_NM, scene_sha256=digest(scene),
                    mujoco=mujoco.__version__)
    if not required.items() <= config.items():
        raise ValueError("Scene or simulator settings changed since policy evaluation")


def references(folder, workers):
    if not 1 <= workers <= 20:
        raise ValueError("Expected 1 to 20 workers")
    config = json.loads((folder / "config.json").read_bytes())
    check_config(config)
    tasks = [(i, s, m) for i, s in enumerate(config["cases"]) for m in METHODS]
    # Only the parent writes. A partial file cannot pass the full matrix check.
    with (folder / "references.jsonl").open("x", encoding="utf-8") as stream:
        with ProcessPoolExecutor(max_workers=min(workers, len(tasks))) as pool:
            for i, row in enumerate(pool.map(reference_episode, tasks), 1):
                print(json.dumps(row, allow_nan=False), file=stream, flush=True)
                print(f"{i}/{len(tasks)} | {row['method']} | map {row['spec']['seed']} | "
                      f"{row['outcome']} | {row['acks']} ACKs | {row['elapsed_s']} s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    try:
        references(args.folder, args.workers)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
