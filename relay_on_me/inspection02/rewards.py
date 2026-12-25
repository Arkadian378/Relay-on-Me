"""Mission rewards. Evaluate once per decision or physics tick."""
import math
from dataclasses import dataclass

from .mission import DEADLINE
from .policy import PANELS


@dataclass(frozen=True)
class Reward:
    team: float
    scout: float
    relay: float
    outcome: str | None


class MissionRewards:
    """One instance per episode. Consume cumulative mission events and odometers."""
    def __init__(self, *, state_version=1, ablation=None):
        if state_version not in (1, 2, 3, 4):
            raise ValueError("Invalid State reward version")
        self.on_site_bonus = 20 if state_version >= 2 else 10
        self.fast_bonus = state_version >= 3 and ablation != "no-speed"
        if state_version >= 3 and ablation == "no-bonus":
            self.on_site_bonus = 0
        self.time = 0.
        self.distance = {"Scout": 0., "Relay": 0.}
        self.captures = {}
        self.acks = {}
        self.outcome = None

    def advance(self, now, events, distance_m, *, collision=False):
        if self.outcome:
            raise RuntimeError("Episode already ended")
        if not self.time <= now <= DEADLINE:
            raise ValueError("Invalid mission time")
        travel = {r: distance_m[r] - previous for r, previous in self.distance.items()}
        if not all(0 <= d < math.inf for d in travel.values()):
            raise ValueError("Invalid odometer")
        if not set(events) <= set(PANELS):
            raise ValueError("Unknown panel")

        # Snapshot immutable event fields. The mission mutates its dictionaries in place.
        captures = {p: (e["capture"], e["sha256"]) for p, e in events.items()}
        acks = {p: (e["confirmed"], e["ack_at_panel"]) for p, e in events.items()
                if "confirmed" in e}
        if (not self.captures.items() <= captures.items() or not self.acks.items() <= acks.items()
                or len({digest for _, digest in captures.values()}) != len(captures)):
            raise ValueError("Changed mission history or repeated photo")
        new_photos = captures.keys() - self.captures.keys()
        new_acks = acks.keys() - self.acks.keys()
        if (any(not self.time <= captures[p][0] <= now for p in new_photos)
                or any(not max(self.time, captures[p][0]) <= acks[p][0] <= now for p in new_acks)):
            raise ValueError("Event outside decision interval")

        # Charge exact unconfirmed photo-seconds, even for sub-second ACKs.
        pending = sum(acks.get(p, (now, False))[0] - max(self.time, t)
                      for p, (t, _) in captures.items() if p not in self.acks)
        team = 30 * len(new_acks) + self.on_site_bonus * sum(bool(acks[p][1]) for p in new_acks)
        if self.fast_bonus:
            # At most six points per unique ACK. Pay for delivery, never for raw RSSI.
            team += sum(max(0., 6. - .25*(acks[p][0]-captures[p][0])) for p in new_acks)
        team -= .1 * (now - self.time) + .05 * pending
        if collision:
            self.outcome = "collision"
            team -= 70  # Failed mission plus contact penalty.
        elif len(acks) == len(PANELS):
            self.outcome = "success"
            team += 100
        elif now == DEADLINE:
            self.outcome = "timeout"
            team -= 50

        self.time = now
        self.distance = {r: distance_m[r] for r in travel}
        self.captures, self.acks = captures, acks
        return Reward(team, team + 2 * len(new_photos) - .02 * travel["Scout"],
                      team - .02 * travel["Relay"], self.outcome)
