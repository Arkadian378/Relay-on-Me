"""Read-only State v3 inference on the short, straight Cyberwave position recording."""
import argparse
import json
import math
from pathlib import Path

from relay_on_me.dashboard.feedback import MAX_AGE, STEP, recording
from relay_on_me.inspection02.demo import Inspection02, RECORDING, START, frozen_actor
from relay_on_me.inspection02.mission import DEADLINE
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.local_motion import HZ, ROLES


def replay(env, actor, frames):
    """Rebuild peer/radio samples at 10 Hz. Discard proposed actions after decoding."""
    if env.active or env.mode != "state" or env.state_version != 3:
        raise ValueError("Use an inactive State v3 environment")
    stride = round(1 / (HZ * STEP))
    env.seed = env.layout.spec["radio"]["seed"]
    start = None
    for i, frame in enumerate(frames):
        if not math.isclose(frame["t"], i*STEP, abs_tol=1e-6):
            # The dashboard also includes a partial final sample at the exact end time.
            if i == len(frames)-1 and (i-1)*STEP < frame["t"] < i*STEP:
                break
            raise ValueError("Nonuniform position replay")
        pair = frame["poses"]
        if frame["stop"] or any(pair[r]["state"] != "fresh" or
                                not 0 <= pair[r]["age_ms"] < 1000*MAX_AGE for r in ROLES):
            start = None
            yield dict(t=frame["t"], status="stop", reason={r: pair[r]["state"] for r in ROLES})
            continue
        if start is not None and (i-start) % stride:
            continue
        poses = {r: (*pair[r]["xyz"][:2], 0.) for r in ROLES}
        if any(not math.dist(poses[r][:2], START[r]) <= .30 for r in ROLES):
            raise ValueError("Outside straight probe area")
        if start is None:
            start = i
            views = env._start_observations(poses)
        else:
            if env.tick+1 >= DEADLINE*HZ:
                raise ValueError("Probe exceeds the mission horizon")
            env.tick += 1
            env.poses = poses
            env._sample()
            if env.tick % HZ:
                continue
            views = env._observe()
        actions, _ = actor.act({0: views}, deterministic=True)
        yield dict(t=frame["t"], status="proposal", segment_s=env.time, poses=poses,
                   age_ms={r: pair[r]["age_ms"] for r in ROLES},
                   goals={r: views[r].decode(actions[0][r]) for r in ROLES})


def main():
    import torch
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recording", type=Path, default=RECORDING)
    args = parser.parse_args()
    torch.set_num_threads(1)
    log = recording(args.recording.resolve())
    actor, source = frozen_actor("state3")
    with MultiAgentEnv(Inspection02(START), state_version=3) as env:
        rows = list(replay(env, actor, log["frames"]))
    print(json.dumps(dict(recording=log["name"], checkpoint=source, assumed_yaw_rad=0,
                          radio="synthetic", intent="hold", commands_sent=0,
                          limit_ms=log["limit_ms"], rows=rows), allow_nan=False))


if __name__ == "__main__":
    main()
