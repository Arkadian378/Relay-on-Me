"""Local RGB and simulated dead reckoning for the MAPPO-Vision actors."""
import math
import random
from dataclasses import dataclass

import numpy as np
from PIL import Image

from .peer import LocalState, ROLES
from .policy import Decision, relay_decision, scout_decision

RGB_SHAPE = (3, 84, 84)


def front_rgb(renderer, data, prefix):
    """Keep the original aspect ratio and full field of view, padding above and below."""
    renderer.update_scene(data, camera=prefix + "front_camera")
    rgb = renderer.render()
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3 or not rgb.size:
        raise ValueError("Expected a nonempty uint8 RGB frame")
    _, height, width = RGB_SHAPE
    image = Image.fromarray(rgb)
    image.thumbnail((width, height), Image.Resampling.BILINEAR)
    canvas = Image.new("RGB", (width, height))
    canvas.paste(image, ((width - image.width) // 2, (height - image.height) // 2))
    return np.ascontiguousarray(np.asarray(canvas).transpose(2, 0, 1), dtype=np.float32) / 255


class Odometry:
    """Synthetic body-frame translation and yaw increments from consecutive physics poses.

    Initialize from the known spawn once. The estimator never snaps back to world XY.
    """
    def __init__(self, role, spawn, initial_pose, seed):
        if role not in ROLES:
            raise ValueError("Unknown rover")
        self.rng = random.Random(f"vision-v1/{role}/{seed}")
        self.estimate = tuple(spawn)
        self.previous = tuple(initial_pose)

    def update(self, physics_pose):
        px, py, theta = self.previous
        x, y, yaw = physics_pose
        if not all(map(math.isfinite, physics_pose)):
            raise ValueError("Invalid odometry sample")
        self.previous = tuple(physics_pose)
        dx, dy = x - px, y - py
        # Provisional independent noise, proportional to travel and turning.
        sigma = .01 * math.hypot(dx, dy)
        forward = dx * math.cos(theta) + dy * math.sin(theta) + self.rng.gauss(0, sigma)
        lateral = dy * math.cos(theta) - dx * math.sin(theta) + self.rng.gauss(0, sigma)
        turn = math.remainder(yaw - theta, math.tau)
        turn += self.rng.gauss(0, .002 * abs(turn))
        ex, ey, heading = self.estimate
        self.estimate = (ex + forward * math.cos(heading) - lateral * math.sin(heading),
                         ey + forward * math.sin(heading) + lateral * math.cos(heading),
                         math.remainder(heading + turn, math.tau))
        return self.estimate


@dataclass(frozen=True)
class VisionDecision(Decision):
    rgb: np.ndarray


class VisionSensors:
    """One local sensor per role. Also use local_state() for outgoing peer datagrams."""
    def __init__(self, layout, role, prefixes, initial_pose, seed):
        self.layout = layout
        self.role = role
        self.prefix = prefixes[role]
        self.odometry = Odometry(role, layout.spawns[role], initial_pose, seed)

    def local_state(self, intent, **telemetry):
        return LocalState(self.odometry.estimate, intent, **telemetry)

    def decision(self, renderer, data, now, own, inbox, *, captured=(), confirmed=()):
        if own.pose_xy_yaw != self.odometry.estimate:
            raise ValueError("Expected this rover's current odometry estimate")
        if self.role == "Scout":
            actor = scout_decision(self.layout, now, own, inbox, captured, confirmed)
        else:
            if captured or confirmed:
                raise ValueError("Relay cannot read Scout events")
            actor = relay_decision(self.layout, now, own, inbox)
        return VisionDecision(actor.observation, actor.actions, actor.mask, actor.targets,
                              front_rgb(renderer, data, self.prefix))
