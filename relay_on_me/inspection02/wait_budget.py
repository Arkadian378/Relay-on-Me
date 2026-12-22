"""State v3 Scout estimates from the route, local JPEGs, ACKs and decoded PeerState."""
from dataclasses import dataclass, replace
from itertools import pairwise
import math

import numpy as np

from .mission import DEADLINE
from .navigation import ScoutRoutes
from .peer import STALE_S
from .scout_rules import ACK_WINDOW_S, HOLD

EXTRA_SCOUT = 7
ROUTE_MARGIN = 1.15


def driving_time(path):
    yaw = -math.pi/2  # facing the panel, first segment is driven in reverse
    seconds = 0.
    for i,(a,b) in enumerate(pairwise(path)):
        angle = math.atan2(b[1]-a[1], b[0]-a[0]) + (math.pi if i == 0 else 0)
        seconds += math.dist(a,b)/.40 + .7 + abs(math.remainder(angle-yaw, 2*math.pi))/.36
        yaw = angle
    return seconds


def remaining_time(layout):
    """Approximate driving time after each shutter, assuming immediate departure."""
    routes = ScoutRoutes(layout)
    times = {"C": 0.}
    for panel, next_panel in (("B","C"), ("A","B")):
        path = routes.path(layout.panels[panel], layout.panels[next_panel])
        seconds = 1. + driving_time(path)
        times[panel] = times[next_panel] + seconds
    return times


def recovery_budget(layout, site):
    """Extra time to withdraw from C if the statically reserved sites cannot cover it."""
    if layout.coverage["C"]["viable"]:
        return 0.
    path = ScoutRoutes(layout).path(layout.panels["C"],layout.spawns["Scout"][:2])
    back = layout.channel.link(site,layout.base)["dbm"]
    for i,p in enumerate(path[1:],1):
        if min(back,layout.channel.link(site,p)["dbm"]) >= layout.channel.midpoint_dbm:
            return ROUTE_MARGIN*driving_time(path[:i+1]) + ACK_WINDOW_S
    return DEADLINE


@dataclass(frozen=True)
class WaitBudget:
    fresh: bool
    probability: float
    service_s: float
    slack_s: float
    pending: int
    age_s: float

    @property
    def feasible(self):
        return (self.fresh and self.pending == 1 and self.service_s <= ACK_WINDOW_S
                and self.slack_s >= max(0., self.service_s-self.age_s))

    def extend(self, decision, gate):
        mask = decision.mask.copy()
        if gate and not self.feasible and mask[1:].any():
            mask[HOLD] = False
        features = [self.fresh, self.probability, min(self.service_s/16,1),
                    max(-1,min(self.slack_s/60,1)), self.pending/3,
                    min(self.age_s/ACK_WINDOW_S,1), self.feasible]
        return replace(decision, mask=mask, observation=np.append(
            decision.observation, np.asarray(features, dtype=np.float32)))


def estimate(layout, times, now, inbox, photos, confirmed, capture_times, recovery_s=0.):
    """Forecast full service including the shutter second. Never inspect a transfer."""
    pending = [p for p in photos if p not in confirmed]
    panel = next(reversed(photos), None)
    age = now-capture_times[panel] if panel else 0.
    # Reserve one final ACK window beyond the remaining drive.
    slack = DEADLINE-now-ROUTE_MARGIN*times.get(panel,0.)
    if panel != "C":
        slack -= ACK_WINDOW_S + recovery_s
    msg = inbox["message"] if (inbox["valid"] and inbox["status"]=="fresh"
                               and 0 <= inbox["age_s"] <= STALE_S) else None
    back = msg["local_link_summary"]["base_dbm"] if msg else None
    known = back is not None and inbox["rx_dbm"] is not None
    probability = 0.
    if known:
        def hop(dbm):
            z = (layout.channel.midpoint_dbm-dbm)/layout.channel.slope_db
            return (1-layout.spec["radio"]["loss"])/(1+math.exp(min(z,700)))
        probability = (hop(inbox["rx_dbm"])*hop(back))**2
    chunks = sum(math.ceil(len(photos[p])/1150) for p in pending)
    # Four ticks for success, five per failed attempt including retry delay.
    service = chunks*(.4 + .5*(1/max(probability,1e-9)-1))
    return WaitBudget(known, probability, service, slack, len(pending), age)
