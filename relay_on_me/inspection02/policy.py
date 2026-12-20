"""MAPPO-State v1. Numeric observations and discrete goals for generated V2 maps."""
import math
import re
from dataclasses import dataclass

import numpy as np

from .mission import DEADLINE
from .peer import LocalState, STALE_S

HIDDEN = (256, 256)
PANELS = ("A", "B", "C")
SCOUT_ACTIONS = ("hold", "advance", "capture", "return")
RELAY_ACTIONS = ("hold", "base", "peer", "probe0", "probe1", "probe2", "probe3")
INTENTS = ("hold", "advance", "turn", "approach", "reverse", "returning", "capture")


@dataclass(frozen=True)
class Decision:
    observation: np.ndarray
    actions: tuple
    mask: np.ndarray
    targets: tuple

    def decode(self, index):
        if (isinstance(index, bool) or not isinstance(index, (int, np.integer))
                or not 0 <= index < len(self.actions) or not self.mask[index]):
            raise ValueError("Invalid or masked action")
        return self.actions[index], self.targets[index]


def _vector(values):
    vector = np.asarray(values, dtype=np.float32)
    if not np.isfinite(vector).all():
        raise ValueError("Non-finite policy input")
    return vector


def _signal(dbm):
    if dbm is None:
        return (0, 0)
    if not math.isfinite(dbm):
        raise ValueError("Invalid received power")
    return (1, max(-1, min(1, (dbm + 72) / 60)))


def _delta(origin, point):
    if point is None:
        return (0, 0)
    return ((point[0] - origin[0]) / 16, (point[1] - origin[1]) / 16)


def _common(layout, now, own, inbox, sender):
    """Only static map data, the rover's own sensors and its decoded Inbox.read()."""
    if not 0 <= now <= DEADLINE:
        raise ValueError("Time outside mission")
    valid = own.pose_valid and all(map(math.isfinite, own.pose_xy_yaw))
    pose = own.pose_xy_yaw if valid else (0, 0, 0)
    age = inbox["age_s"]
    fresh = (inbox["valid"] and inbox["status"] == "fresh" and
             age is not None and 0 <= age <= STALE_S)
    msg = inbox["message"] if fresh else None
    if msg and (msg["robot_id"] != sender or not msg["pose_valid"]):
        raise ValueError("Invalid peer message")
    peer = msg["pose_xy_yaw"] if msg else None
    signals = msg["local_link_summary"] if msg else {}
    values = [
        1 - now / DEADLINE, valid, *_delta(layout.bounds, pose),
        math.sin(pose[2]), math.cos(pose[2]), *_delta(pose, layout.base),
        *_signal(own.base_dbm), bool(msg), age is not None,
        min(age / STALE_S, 1) if age is not None else 0,
        *_signal(inbox["rx_dbm"] if msg else None),
        *_delta(pose, peer), math.sin(peer[2]) if peer else 0,
        math.cos(peer[2]) if peer else 0, *_signal(signals.get("base_dbm")),
        *(bool(msg) and msg["intent"] == intent for intent in INTENTS),
    ]
    for point in layout.panels.values():
        values.extend(_delta(pose, point))
    return values, pose, valid, msg


def scout_decision(layout, now, own: LocalState, inbox, captured, confirmed):
    """Panel IDs from local shutter and ACK events only. Inspections follow A, B, C."""
    captured, confirmed = set(captured), set(confirmed)
    if not confirmed <= captured or captured != set(PANELS[:len(captured)]):
        raise ValueError("Inconsistent Scout progress")
    values, pose, valid, _ = _common(layout, now, own, inbox, "Relay")
    target = layout.panels[PANELS[len(captured)]] if len(captured) < 3 else None
    home = layout.spawns["Scout"][:2]
    at_panel = target is not None and math.dist(pose[:2], target) <= .10
    ready = at_panel and own.intent == "hold"
    values.extend([*(p in captured for p in PANELS), *(p in confirmed for p in PANELS),
                   *_delta(pose, home), ready])
    mask = [True, valid and target is not None and not ready, valid and ready,
            valid and bool(captured - confirmed) and math.dist(pose[:2], home) > .10]
    return Decision(_vector(values), SCOUT_ACTIONS, np.asarray(mask), (None, target, None, home))


def relay_decision(layout, now, own: LocalState, inbox):
    """Select reachable sites. Peer-dependent features and goals expire together."""
    values, pose, valid, msg = _common(layout, now, own, inbox, "Scout")
    progress = msg["mission_progress"] if msg else None
    ack = msg["last_base_ack_seq"] if msg else None
    # PeerState v1 carries a display string. Unknown formats must remain unknown.
    report = re.fullmatch(r"([ABC]) · ([0-3])/3 captured", progress or "")
    values.extend([*(bool(report) and report[1] == p for p in PANELS),
                   int(report[2]) / 3 if report else 0, ack is not None, (ack or 0) / 3])

    def nearest(point):
        return min(layout.grid.sites, key=lambda site: math.dist(site, point[:2]))

    goals = [nearest(layout.base), nearest(msg["pose_xy_yaw"]) if msg else None,
             *layout.probes, *([None] * (4 - len(layout.probes)))]
    mask = [True]
    for goal in goals:
        values.extend([goal is not None, *_delta(pose, goal)])
        mask.append(valid and goal is not None and math.dist(pose[:2], goal) > .10)
    return Decision(_vector(values), RELAY_ACTIONS, np.asarray(mask), (None, *goals))


def critic_state(scout: Decision, relay: Decision, links):
    """Centralized training only. Live channel samples never enter an actor."""
    return _vector([*scout.observation, *scout.mask, *relay.observation, *relay.mask,
                    *(links[edge]["p"] for edge in ("sr", "rb", "sb"))])
