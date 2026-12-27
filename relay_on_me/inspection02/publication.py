"""Translate validated dashboard layouts into Cyberwave scene resources."""
import hashlib
import json
import math

from relay_on_me.diagnostics.playground import ASSET
from .warehouse import objects


def geometry_id(layout):
    """Identify physical resources independently of radio settings and favorite names."""
    def coords(values):
        return [float(v) if v else 0. for v in values]
    parts = sorted((coords(pos), coords(size), color) for _, pos, size, color in layout.boxes)
    starts = {role: coords(pose) for role, pose in layout.spawns.items()}
    raw = json.dumps([ASSET, parts, starts], sort_keys=True, allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def scene_plan(layout):
    twins = {}
    for role, (x, y, yaw) in layout.spawns.items():
        twins[role] = dict(name=role, position_x=x, position_y=y, position_z=.05,
                           rotation_w=math.cos(yaw/2), rotation_x=0., rotation_y=0.,
                           rotation_z=math.sin(yaw/2), fixed_base=False)
    return twins, list(objects(layout.boxes))
