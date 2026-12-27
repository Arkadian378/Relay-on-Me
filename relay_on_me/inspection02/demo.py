"""Run frozen MAPPO actors in local MuJoCo with a recorded start or a portable scene."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from relay_on_me import ROOT
from relay_on_me.dashboard.feedback import snapshots
from relay_on_me.learning.evaluate import digest, policies
from relay_on_me.learning.artifacts import PROTOCOL, checkpoint
from relay_on_me.local_motion import HZ, ROLES
from .camera import LENS_M, NEAR_M
from .environments import radio_config
from .environments_v2 import LayoutV2
from .mission import DEADLINE
from .multiagent import MultiAgentEnv
from .physics import WHEEL_TORQUE_NM
from .replay import build_replay
from .warehouse import ARCHIVE, BASE, PANELS, WALLS

RECORDING = ROOT / ".dist/runs/cloud-20261219T235853Z"
START = {"Scout": (0., -.75), "Relay": (0., .75)}
MODES = {"state3": ("state", 3), "vision4": ("vision", 4)}


class Inspection02(LayoutV2):
    """Keep the original export, including dividers joined to the south wall."""
    def __init__(self, xy, wall_db=38):
        spawns = {}
        for role, origin in START.items():
            point = xy[role]
            if not math.dist(origin, point) <= .30:
                raise ValueError(f"{role} outside the straight motion probe area")
            spawns[role] = (*point, 0.)  # No orientation in the straight-line probe.
        super().__init__(dict(version=2, shape="rectangle", width=10.5, depth=6.45,
                              base=BASE, panels=PANELS, spawns=spawns, obstacles=[],
                              radio=radio_config(dict(seed=7, wall_db=wall_db))))

    def _add_obstacles(self, obstacles):
        self.walls = WALLS.copy()

    def scene(self):
        return ARCHIVE


def recorded_start(folder, phase):
    rows = [r for r in snapshots(folder.resolve() / "motion.jsonl") if r["phase"] == phase]
    if len(rows) != 1 or any(not rows[0][r]["xyz"] or rows[0][r]["updates"] <= 0 for r in ROLES):
        raise ValueError(f"Expected one complete SDK v0 snapshot for {phase}")
    return {r: rows[0][r]["xyz"][:2] for r in ROLES}


def frozen_actor(arm):
    protocol = json.loads(PROTOCOL.read_bytes())
    if digest(ARCHIVE) != protocol["runtime"]["scene_sha256"]:
        raise ValueError("Unexpected Inspection 02 export")
    return _load_actor(arm)


def _load_actor(arm):
    source = json.loads(PROTOCOL.read_bytes())["sources"][arm]["7"]
    path = checkpoint(arm, 7, source)
    if not path.is_file():
        raise FileNotFoundError(f"Run python -m relay_on_me.models --arm {arm} first")
    if digest(path) != source["sha256"]:
        raise ValueError("Unexpected demo checkpoint")
    models, meta = policies([path])
    key = f"update-{source['update']:06d}"
    actor = models[key]
    if (meta[key]["sha256"] != source["sha256"] or actor.ablation
            or (actor.mode, actor.state_version) != MODES[arm]):
        raise ValueError("Unexpected demo checkpoint")
    return actor, source


class DemoEnv(MultiAgentEnv):
    """Save the pre-integration state and the actual local controls for each interval."""
    source = "inspection02"

    def _drives(self, commands):
        drives = super()._drives(commands)
        self.record(commands, drives)
        return drives

    def record(self, commands, drives):
        progress = {p: [len(tr.base), tr.seq, len(tr.chunks)] for p,tr in self.transfers.items()}
        row = dict(t=self.time, scout=self.poses["Scout"], relay=self.poses["Relay"],
                   state=self.intent["Scout"], panel="ABC"[min(2, len(self.photos))],
                   links=self.links, peers=self.inboxes, progress=progress, policy=commands,
                   scout_v=drives["Scout"][0], differential=drives["Scout"][1],
                   relay_v=drives["Relay"][0], relay_differential=drives["Relay"][1])
        print(json.dumps(row, allow_nan=False), file=self.trace)

    def run(self, folder, actor, metadata):
        views, _ = self.reset()
        folder.mkdir(parents=True, exist_ok=False)
        with (folder/"trace.jsonl").open("w", encoding="utf-8") as self.trace:
            while self.active:
                actions, _ = actor.act({0: views}, deterministic=True)
                views, _, _, _, info = self.step(actions[0])
            self.record({}, dict.fromkeys(ROLES, (0., 0.)))
        for panel, tr in self.transfers.items():
            photo = self.photos[panel]
            (folder/f"scout_{panel}.jpg").write_bytes(photo)
            if "received" in self.events[panel]:
                (folder/f"base_{panel}.jpg").write_bytes(tr.received)
            self.events[panel].update(bytes=len(photo), attempts=tr.attempts,
                                      drops=tr.drops, chunks=len(tr.chunks))
        summary = dict(**info, events=self.events, distance_m=self.distance,
                       source=self.source, demo=metadata, method=folder.name,
                       deadline_s=DEADLINE, hz=HZ, radio=self.layout.spec["radio"],
                       wheel_torque_nm=WHEEL_TORQUE_NM, peer_protocol=self.peers.summary(),
                       camera=dict(position_in_camera_link_m=LENS_M, near_m=NEAR_M, settled=True))
        (folder/"summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False),
                                           encoding="utf-8")
        return summary


class PortableEnv(DemoEnv):
    source = "portable"

    @staticmethod
    def _load_scene(layout):
        from .portable import portable_scene
        return portable_scene(layout)


def main():
    import torch
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--recording", type=Path, default=RECORDING)
    group.add_argument("--portable", action="store_true", help="Simple local carts and nominal starts")
    parser.add_argument("--arm", choices=(*MODES, "both"), default="state3")
    parser.add_argument("--phase", choices=("baseline", "after Scout", "after Relay"))
    parser.add_argument("--wall-db", type=int, choices=(12, 38), default=38)
    args = parser.parse_args()
    torch.set_num_threads(1)
    if args.portable and args.phase:
        parser.error("--phase requires a recording")
    phase = args.phase or "after Relay"
    xy = START if args.portable else recorded_start(args.recording, phase)
    layout = Inspection02(xy, args.wall_db)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    env_type = PortableEnv if args.portable else DemoEnv
    folder = ROOT/".dist"/env_type.source/f"7-{stamp}"
    if args.portable:
        print("Portable demo: simplified carts, nominal starts, synthetic radio. Outside the benchmark.")
    for arm in MODES if args.arm == "both" else (args.arm,):
        actor, source = _load_actor(arm) if args.portable else frozen_actor(arm)
        metadata = dict(recording=None if args.portable else args.recording.name,
                        phase="nominal" if args.portable else phase, start_xy=xy,
                        assumed_yaw_rad=0, init_seed=7, checkpoint=source,
                        physics="local MuJoCo", radio="synthetic", live=False)
        with env_type(layout, actor.mode, state_version=actor.state_version) as env:
            result = env.run(folder/arm, actor, metadata)
        print(arm, result["outcome"], result["elapsed_s"], "s", result["confirmed"], "ACK")
    build_replay(folder)


if __name__ == "__main__":
    main()
