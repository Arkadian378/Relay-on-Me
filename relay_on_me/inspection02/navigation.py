"""Interruptible V2 waypoint control for discrete decisions."""
import heapq
import math
from collections import defaultdict
from itertools import pairwise

from .mission import RouteFollower


class ScoutRoutes:
    """Stay on the same corridors excluded from the Relay grid, including on return."""
    def __init__(self, layout):
        self.edges = defaultdict(set)
        for route in [*layout.routes.values(), layout.home]:
            for a, b in pairwise(route):
                self.edges[a].add(b)
                self.edges[b].add(a)

    def path(self, start, goal):
        queue = [(0., start, [start])]
        visited = set()
        while queue:
            cost, point, path = heapq.heappop(queue)
            if point == goal:
                return path
            if point in visited:
                continue
            visited.add(point)
            for other in self.edges[point] - visited:
                heapq.heappush(queue, (cost + math.dist(point, other), other, path + [other]))
        raise ValueError("Unreachable Scout goal")


class Navigator:
    def __init__(self, layout, role):
        self.scout = role == "Scout"
        self.network = ScoutRoutes(layout) if self.scout else layout.grid
        self.panels = set(layout.panels.values()) if self.scout else set()
        self.anchor = layout.spawns[role][:2]
        self.remaining = []
        self.goal = None

    def _plan(self, xy, goal):
        # A partial leg can be retraced or completed. Never jump to an unrelated
        # grid node across an obstacle when the policy changes its mind.
        candidates = [self.network.path(node, goal)
                      for node in [self.anchor, *self.remaining[:1]]]
        def distance(path):
            return math.dist(xy, path[0]) + sum(math.dist(a, b) for a, b in pairwise(path))
        path = min(candidates, key=distance)
        if self.remaining and path[0] == self.anchor:
            self.anchor = self.remaining[0]
        self.remaining = path
        self.goal = goal

    def command(self, pose, goal):
        if goal is None:
            return "hold", 0., 0.
        if goal != self.goal:
            self._plan(pose[:2], goal)
        while self.remaining and math.dist(pose[:2], self.remaining[0]) <= .037:
            self.anchor = self.remaining.pop(0)
        if not self.remaining:
            return "hold", 0., 0.
        target = self.remaining[0]
        # Back out of the inspection bay before turning to face the next waypoint.
        reverse = self.anchor in self.panels
        leg = [target, self.anchor] if reverse else [target]
        follower = RouteFollower({"leg": leg}, planar=True)
        state, speed, turn = follower.command("reverse" if reverse else "approach", pose, "leg")
        if not self.scout:
            return ("advance" if speed else "turn"), min(.36, speed), turn
        return state, speed, turn
