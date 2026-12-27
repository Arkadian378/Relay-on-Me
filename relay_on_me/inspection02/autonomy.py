"""State v3 on external pose feedback. The default exercise is entirely offline."""
import math

import mujoco as mj

from relay_on_me.local_motion import HZ, ROLES
from .demo import Inspection02, START, frozen_actor
from .multiagent import MultiAgentEnv


def catalog_drive(speed, turn):
    """Signed m/s and rad/s. Beast accepts one catalog direction at a time."""
    if not (abs(speed) <= .46 and abs(turn) <= .30):
        raise ValueError("Invalid drive")
    if speed:
        return ("move_forward" if speed > 0 else "move_backward"), speed, 0.
    if turn:
        # A provisional yaw gain for the hosted bridge, independent of wheel radius.
        return ("turn_left" if turn > 0 else "turn_right"), 0., 2.5*turn
    return "stop", 0., 0.


def check_path(poses, boxes):
    """Conservative XY clearance check. Remote contact forces are unavailable."""
    if math.dist(poses["Scout"][:2], poses["Relay"][:2]) < .48:
        raise RuntimeError("Insufficient rover separation")
    for x, y, yaw in poses.values():
        if not all(map(math.isfinite, (x, y, yaw))):
            raise ValueError("Invalid pose")
        for _, (a, b, _), (w, d, _), _ in boxes:
            if math.hypot(max(0, abs(x-a)-w/2), max(0, abs(y-b)-d/2)) < .24:
                raise RuntimeError("Insufficient obstacle clearance")


class FeedbackMission(MultiAgentEnv):
    def __init__(self, actor, photo, layout=None):
        super().__init__(layout or Inspection02(START), state_version=3)
        self.seed = self.layout.spec["radio"]["seed"]
        self.actor = actor
        self.photo = photo

    def _photo(self):
        return self.photo(self)

    def start(self, poses):
        for role, spawn in self.layout.spawns.items():
            if math.dist(poses[role][:2], spawn[:2]) > .10:
                raise ValueError("Unexpected rover spawn")
        check_path(poses, self.layout.boxes)
        self._start_observations(poses.copy())
        self.active = True

    def drive(self):
        if not self.active:
            raise RuntimeError("Inactive mission")
        if self.tick % HZ == 0:
            actions, _ = self.actor.act({0: self.decisions.copy()}, deterministic=True)
            self.commands, _ = self._begin_decision(actions[0])
        return {r: catalog_drive(*v) for r, v in self._drives(self.commands).items()}

    def feedback(self, poses):
        if not self.active:
            raise RuntimeError("Inactive mission")
        check_path(poses, self.layout.boxes)
        if any(math.dist(self.poses[r][:2], poses[r][:2]) > .25 for r in ROLES):
            raise RuntimeError("Discontinuous rover position")
        result = self._advance_poses(poses, collision=False)
        self.active = not result.outcome
        if self.active and self.tick % HZ == 0:
            self._observe()


def local_photo(env):
    """Render the local export only for the offline exercise."""
    for role, (x, y, yaw) in env.poses.items():
        q = env.data.joint(env.prefixes[role]+"spawn").qpos
        q[:2] = x, y
        q[3:7] = math.cos(yaw/2), 0., 0., math.sin(yaw/2)
    mj.mj_forward(env.model, env.data)
    return MultiAgentEnv._photo(env)


def exercise(actor, layout=None):
    """Run the same two actors through an ideal, delay-free cmd_vel model."""
    with FeedbackMission(actor, local_photo, layout) as env:
        env.start(env.layout.spawns)
        while env.active:
            poses = {}
            for role, (_, speed, yaw_rate) in env.drive().items():
                x, y, yaw = env.poses[role]
                poses[role] = (x + speed*math.cos(yaw)/HZ, y + speed*math.sin(yaw)/HZ,
                               math.remainder(yaw + yaw_rate/HZ, 2*math.pi))
            env.feedback(poses)
        return dict(**env._info(), distance=env.distance)


if __name__ == "__main__":
    import torch
    torch.set_num_threads(1)
    result = exercise(frozen_actor("state3")[0])
    print("Offline kinematics", result["outcome"], result["elapsed_s"], "s",
          result["confirmed"], "ACK", result["distance"])
