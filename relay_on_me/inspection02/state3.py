"""Shared v3 local observations, action masks and per-episode coordination."""
from dataclasses import replace
import math

import numpy as np

from .corridor import RelayPermit, ScoutPermit, fresh, plan
from .policy import PANELS, RELAY_ACTIONS
from .scout_rules import ACK_WINDOW_S, HOLD, RETURN
from .wait_budget import estimate, recovery_budget, remaining_time

ABLATIONS = ("no-gate", "no-support", "no-crossing", "no-speed", "no-bonus", "no-guards",
             "no-recovery")
RELAY_V3 = (*RELAY_ACTIONS, "support")
SUPPORT = RELAY_V3.index("support")
EXTRA_RELAY = 12


def check_version(mode, version, ablation):
    if (version not in {"state": (1,2,3), "vision": (1,3,4)}.get(mode, ())
            or (ablation is not None and (version not in (3,4) or ablation not in ABLATIONS))):
        raise ValueError("Expected State v1/v2/v3 or Vision v1/v3/v4, ablations require v3 or v4")


def margin(layout, point, panel):
    return min(layout.channel.link(point,x)["dbm"] for x in
               (layout.panels[panel],layout.base))-layout.channel.midpoint_dbm


class State3:
    def __init__(self, layout, ablation=None):
        self.layout = layout
        self.ablation = ablation
        self.times = remaining_time(layout)
        self.sites = {p:max(layout.grid.sites,key=lambda xy:margin(layout,xy,p)) for p in PANELS}
        self.reserve = 0. if ablation=="no-recovery" else recovery_budget(layout,self.sites["C"])
        self.plan = None if ablation in ("no-support","no-crossing") else plan(layout,self.sites["A"])
        self.reset()

    def reset(self):
        self.scout = ScoutPermit(self.plan) if self.plan else None
        self.relay = RelayPermit(self.plan) if self.plan else None
        self.acked = 0
        self.requested = False
        self.waits = {}
        self.support_steps = 0

    def signal(self, role):
        if not self.plan:
            return None
        if role == "Scout":
            return "released" if self.scout.granted is not None else None
        return self.relay.signal()

    def receive(self, now, inbox, own, nav, count):
        msg = fresh(inbox["Relay"],"Scout")
        if msg and msg["last_base_ack_seq"] is not None:
            self.acked = max(self.acked,msg["last_base_ack_seq"])
        if self.plan:
            self.scout.update(now,inbox["Scout"],own["Scout"].pose_xy_yaw,nav["Scout"],count)
            self.relay.update(now,inbox["Relay"],own["Relay"].pose_xy_yaw,nav["Relay"],
                              nav["Relay"].goal == self.plan.stage and self.requested)

    def scout_view(self, decision, now, inbox, photos, confirmed, capture_times, rules):
        budget = estimate(self.layout,self.times,now,inbox,photos,confirmed,capture_times,self.reserve)
        first = rules.window == ACK_WINDOW_S-1 and budget.pending
        panel = next(reversed(photos),None)
        gate = first and panel in ("A","B") and self.ablation != "no-gate"
        result = budget.extend(decision,gate)
        if self.scout and self.scout.granted is not None:
            result.mask[RETURN] = False
            if not result.mask.any():
                result.mask[HOLD] = True
        if first:
            self.waits[panel] = dict(predicted_s=round(min(budget.service_s,181.),2),
                                     slack_s=round(budget.slack_s,2), feasible=budget.feasible,
                                     allowed=bool(result.mask[HOLD]))
        return result

    def relay_view(self, decision, own):
        xy = own.pose_xy_yaw[:2]
        panel = PANELS[min(self.acked,2)]
        staged = self.relay is not None and self.relay.ready is not None
        released = self.relay is not None and self.relay.accepted is not None
        goal = self.sites[panel]
        if self.plan:
            goal = self.plan.goal if released else self.plan.stage
        mask = np.append(decision.mask, own.pose_valid and self.ablation != "no-support")
        if staged:
            mask[:] = False
            mask[SUPPORT if released and own.pose_valid else HOLD] = True
        elif not self.plan and math.dist(goal,xy) < .10:
            mask[SUPPORT] = False
        signals = [max(-1,min(1,margin(self.layout,xy,p)/40)) for p in PANELS]
        extra = [self.acked/3, *(panel==p for p in PANELS), *signals,
                 (goal[0]-xy[0])/16, (goal[1]-xy[1])/16, bool(self.plan), staged, released]
        return replace(decision, actions=RELAY_V3, mask=mask, targets=(*decision.targets,goal),
                       observation=np.append(decision.observation,np.asarray(extra,dtype=np.float32)))

    def record(self, action):
        self.requested = action == SUPPORT
        self.support_steps += int(self.requested)

    def summary(self):
        return dict(waits=self.waits, reserve_s=self.reserve,
                    support_steps=self.support_steps, crossing=bool(self.plan),
                    ready_s=self.relay.ready if self.plan else None,
                    granted_s=self.scout.granted if self.plan else None,
                    accepted_s=self.relay.accepted if self.plan else None,
                    arrived_s=self.relay.arrived if self.plan else None)
