"""Pair independently stamped Cyberwave v0 positions and rotations for simulation."""
import math
from threading import Lock

from relay_on_me.dashboard.feedback import MAX_AGE, ROLES, finite


def decode(topic, payload):
    fields = payload.get(topic, payload)
    if not isinstance(fields, dict):
        raise ValueError("Invalid pose")
    values = tuple(fields[k] for k in ("xyz" if topic == "position" else "wxyz"))
    if not all(map(finite, values)):
        raise ValueError("Invalid coordinate")
    if topic == "position":
        return values[:2]
    norm = math.hypot(*values)
    if not .98 <= norm <= 1.02:
        raise ValueError("Invalid quaternion")
    w, x, y, z = (v/norm for v in values)
    if 1 - 2*(x*x+y*y) < .9:
        raise ValueError("Rover is not upright")
    return (math.atan2(2*(w*z+x*y), 1-2*(y*y+z*z)),)


class PoseGuard:
    def __init__(self):
        self.lock = Lock()
        self.latest = {}
        self.counts = {}

    def receive(self, role, topic, payload, retained, now):
        if (role not in ROLES or topic not in ("position", "rotation") or retained
                or not isinstance(payload, dict) or payload.get("source_type") != "sim"):
            return False
        try:
            stamp = payload.get("timestamp_ms")
            if stamp is None:
                stamp = payload["timestamp"]
                if not finite(stamp):
                    return False
                stamp *= 1000
            if not finite(stamp) or not finite(now):
                return False
            value = decode(topic, payload)
        except (KeyError, ValueError, TypeError, OverflowError):
            return False
        key = role, topic
        with self.lock:
            old = self.latest.get(key)
            if old and (stamp <= old[0] or now < old[1]):
                return False
            self.latest[key] = stamp, now, value
            label = role + "/" + topic
            self.counts[label] = self.counts.get(label, 0) + 1
            return True

    def read(self, now):
        """Return paired XY/yaw and the earliest expiry, or inhibit both drives."""
        with self.lock:
            rows = self.latest.copy()
        if len(rows) != 4:
            return None
        stamps, arrivals, _ = zip(*rows.values())
        expiry = min(arrivals) + MAX_AGE
        if not max(arrivals) <= now < expiry or max(stamps) - min(stamps) > 150:
            return None
        return {r: rows[r, "position"][2] + rows[r, "rotation"][2] for r in ROLES}, expiry
