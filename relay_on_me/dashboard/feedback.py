"""Passive Inspection 02 v0 feedback, with a replayable position watchdog."""
import json
import math
import re
import time
from pathlib import Path
from threading import Lock

from cyberwave.data.state_representation import cartesian_pose_from_position_payload
from cyberwave.mqtt import pass_message

from relay_on_me import ROOT
from relay_on_me.diagnostics.playground import ASSET, PROJECT, playground_client, prepare
from relay_on_me.diagnostics.pose_probe import xyz
from relay_on_me.inspection02.warehouse import SCENE

ROLES = ("Scout", "Relay")
MAX_AGE = 0.30  # Provisional local receipt-age budget. No synchronized cloud clock.
STEP = 0.05


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


class PositionGuard:
    """Only accepted position arrivals refresh the clock. Never publish commands."""

    def __init__(self):
        self.lock = Lock()
        self.latest = {}
        self.stamps = {}
        self.first = {}
        self.counts = dict.fromkeys(ROLES, 0)

    def update(self, role, point, arrived, stamp=None):
        if (role not in ROLES or not finite(arrived) or len(point) != 3
                or not all(map(finite, point))):
            return False
        with self.lock:
            if role in self.latest and arrived < self.latest[role][0]:
                return False
            if stamp is not None:
                if not finite(stamp) or stamp <= self.stamps.get(role, -math.inf):
                    return False
                self.stamps[role] = stamp
            self.first.setdefault(role, tuple(point))
            self.latest[role] = arrived, tuple(point)
            self.counts[role] += 1
            return True

    def receive(self, role, payload, retained, arrived):
        if retained or not isinstance(payload, dict) or payload.get("source_type") != "sim":
            return False
        try:
            # The SDK decoder may supply defaults for missing elements.
            xyz(payload.get("position", payload))
            stamp = payload.get("timestamp_ms")
            if stamp is None:
                stamp = payload["timestamp"]
                if not finite(stamp):
                    return False
                stamp *= 1000
            if not finite(stamp):
                return False
            point = cartesian_pose_from_position_payload(payload).translation_dict()
            return self.update(role, xyz(point), arrived, stamp)
        except (ValueError, KeyError, TypeError, OverflowError, AttributeError):
            return False

    def sample(self, now, connected=True):
        with self.lock:
            pair = {}
            for role in ROLES:
                if role not in self.latest:
                    pair[role] = dict(state="missing", count=0)
                    continue
                arrived, point = self.latest[role]
                age = round(now - arrived, 6)
                state = "fresh" if connected and 0 <= age < MAX_AGE else "stale"
                pair[role] = dict(state=state, xyz=point, age_ms=round(age * 1000, 3),
                                  count=self.counts[role],
                                  offset_m=math.dist(self.first[role][:2], point[:2]))
            return dict(poses=pair, stop=any(p["state"] != "fresh" for p in pair.values()))

    def guard(self, requested, now, connected=True):
        """For consumers of v0 feedback only. Local manual driving has its own clock."""
        return "stop" if self.sample(now, connected)["stop"] else requested


def snapshots(path):
    """Sparse SDK views have a separate time origin and include rotation updates."""
    if not path.is_file() or path.resolve() != path:
        return []
    result = []
    baseline = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["phase"] not in ("rest", "baseline", "after Scout", "after Relay"):
            continue
        if not finite(row["elapsed_s"]):
            continue
        entry = dict(phase=row["phase"], t=row["elapsed_s"])
        for role in ROLES:
            data = row["poses"][role]["v0"]
            point = xyz(data["xyz"]) if data["xyz"] is not None else None
            if row["phase"] == "baseline" and point:
                baseline[role] = point
            delta = math.dist(point[:2], baseline[role][:2]) if point and role in baseline else None
            entry[role] = dict(xyz=point, updates=int(data["updates"]), delta_m=delta)
        result.append(entry)
    return result


def recording(folder: Path):
    path = folder / "poses.json"
    if path.resolve() != path:
        raise ValueError("Invalid pose log")
    raw = json.loads(path.read_text(encoding="utf-8"))
    events = []
    for role in ROLES:
        previous = -math.inf
        for t, point in raw.get(role + "/position", []):
            if not finite(t) or t < previous:
                raise ValueError("Invalid arrival order")
            previous = t
            events.append((t, role, point))
    if not events:
        raise ValueError("Missing position samples")
    events.sort(key=lambda e: e[0])
    start, end = events[0][0], events[-1][0]
    if end - start > 600:
        raise ValueError("Unsupported duration")
    guard = PositionGuard()
    frames = []
    cursor = 0
    for tick in range(math.ceil((end-start)/STEP)+1):
        now = min(round(start+tick*STEP, 6), end)
        while cursor < len(events) and events[cursor][0] <= now:
            t, role, point = events[cursor]
            if not guard.update(role, point, t):
                raise ValueError("Invalid point")
            cursor += 1
        frames.append(dict(t=round(now-start, 6), **guard.sample(now)))
    try:
        views = snapshots(folder / "motion.jsonl")
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        views = []
    return dict(name=folder.name, frames=frames, snapshots=views, limit_ms=int(1000*MAX_AGE))


def latest_recording(root=ROOT/".dist"/"runs"):
    for folder in sorted(root.glob("cloud-*"), reverse=True):
        if re.fullmatch(r"cloud-\d{8}T\d{6}Z", folder.name):
            try:
                return recording(folder)
            except (OSError, ValueError, KeyError, TypeError, OverflowError, AttributeError):
                continue
    return None


class LiveMonitor:
    """Subscribe only to the SDK v0 position source. No simulation lifecycle calls."""

    def __init__(self, client, pair):
        self.client = client
        self.guard = PositionGuard()
        self.start = time.monotonic()
        if client.config.runtime_mode != "simulation" or not client.config.mqtt_use_tls:
            raise RuntimeError("Expected simulation and MQTT/TLS")
        mqtt = client.mqtt
        mqtt.connect()
        if not mqtt.connected:
            raise RuntimeError("MQTT unavailable")
        for role in ROLES:
            topic = f"{mqtt.topic_prefix}cyberwave/twin/{pair[role].uuid}/position"

            @pass_message
            def listen(payload, message, role=role, topic=topic):
                if message.topic == topic:
                    self.guard.receive(role, payload, message.retain, time.monotonic())

            mqtt.subscribe(topic, listen, subscriber_key="dashboard-positions")

    def sample(self):
        now = time.monotonic()
        connected = bool(self.client.mqtt.connected)
        return dict(t=round(now-self.start, 3), connected=connected, limit_ms=int(1000*MAX_AGE),
                    **self.guard.sample(now, connected))

    @classmethod
    def connect(cls, publication=None):
        client = playground_client()
        try:
            space, = client.workspaces.list()
            asset = client.assets.get_by_registry_id(ASSET)
            if publication is None:
                pair = prepare(client, space, asset, False, SCENE, passive=True)
            else:
                project, = [p for p in client.projects.list(workspace_id=space.uuid)
                            if p.name == PROJECT]
                marker = "Relay on Me dashboard geometry " + publication["geometry_id"]
                scene, = [s for s in client.environments.list(project_id=project.uuid)
                          if s.description == marker and s.project_uuid == project.uuid]
                slug = scene.slug or "environments/"+scene.uuid
                if publication["url"] != "https://cyberwave.com/"+slug:
                    raise ValueError("Reverify the Cyberwave scene")
                items = client.twins.list(environment_id=scene.uuid)
                pair = {t.name:t for t in items}
                if (len(items) != 2 or set(pair) != set(ROLES)
                        or len({t.uuid for t in items}) != 2
                        or any(t.environment_uuid != scene.uuid or t.asset_uuid != asset.uuid
                               or t.fixed_base for t in items)):
                    raise ValueError("Unexpected Cyberwave rover pair")
            return cls(client, pair)
        except BaseException:
            client.disconnect()
            raise
