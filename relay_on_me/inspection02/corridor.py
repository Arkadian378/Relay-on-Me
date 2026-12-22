"""State v3 one-way corridor handoff. Roles exchange only PeerState flags."""
from dataclasses import dataclass
from itertools import pairwise
import math

from .environments_v2 import RelayGrid, crosses_segments, panel_box, point_distance
from .navigation import ScoutRoutes
from .peer import STALE_S


def fresh(inbox, sender):
    if (inbox["valid"] and inbox["status"] == "fresh" and
            0 <= inbox["age_s"] <= STALE_S):
        msg = inbox["message"]
        if msg and msg["robot_id"] == sender and msg["pose_valid"]:
            return msg
    return None


def separated(first, second):
    for a,b in pairwise(first):
        for c,d in pairwise(second):
            if crosses_segments(a,b,c,d) or min(point_distance(p,x,y) for p,x,y in
                    ((a,c,d),(b,c,d),(c,a,b),(d,a,b))) < .90:
                return False
    return True


@dataclass(frozen=True)
class Plan:
    grid: RelayGrid
    stage: tuple
    goal: tuple
    path: tuple
    onward: tuple


def plan(layout, stage):
    """Only propose sharing when the reserved grid leaves B or C uncovered."""
    if all(layout.coverage[p]["viable"] for p in "BC"):
        return None
    blocks = [*layout.walls.values(), (*layout.base,.38,.42),
              *map(panel_box,layout.panels.values())]
    grid = RelayGrid(layout.spawns["Relay"][:2],blocks,[])
    onward = tuple(ScoutRoutes(layout).path(layout.panels["B"],layout.panels["C"]))
    candidates = []
    for xy in grid.sites:
        level = min(layout.channel.link(xy,p)["dbm"] for p in
                    (layout.base,layout.panels["B"],layout.panels["C"]))
        if level >= layout.channel.midpoint_dbm:
            candidates.append((level,xy))
    for _,xy in sorted(candidates, reverse=True):
        path = tuple(grid.path(stage,xy))
        if len(path)>1 and separated(path,onward):
            return Plan(grid,stage,xy,path,onward)
    return None


class ScoutPermit:
    """A grant is irreversible. No return toward the released route, even on loss."""
    def __init__(self, path):
        self.path = path
        self.granted = None

    def update(self, now, inbox, pose, nav, count):
        msg = fresh(inbox,"Relay")
        if (self.granted is not None or not msg or msg.get("corridor") != "ready"
                or count != 1 or nav.goal != self.path.onward[0]):
            return
        suffix = [pose[:2], *nav.remaining, *self.path.onward]
        if separated(self.path.path,suffix):
            self.granted = now


class RelayPermit:
    """Accept an explicit grant only after staging. Never infer it from silence."""
    def __init__(self, path):
        self.path = path
        self.ready = self.accepted = self.arrived = None

    def update(self, now, inbox, pose, nav, requested):
        if (self.ready is None and requested and not nav.remaining
                and nav.anchor == self.path.stage and math.dist(pose[:2],self.path.stage) <= .05):
            self.ready = now
        if self.ready is None:
            return
        msg = fresh(inbox,"Scout")
        if self.accepted is None and msg and msg.get("corridor") == "released":
            self.accepted = now
            nav.network = self.path.grid
        if (self.accepted is not None and self.arrived is None and
                math.dist(pose[:2],self.path.goal) <= .10):
            self.arrived = now

    def signal(self):
        return "ready" if self.ready is not None and self.accepted is None else None
