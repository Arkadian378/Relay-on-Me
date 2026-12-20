"""Passive Cyberwave Playground diagnostic. Open Simulate > Playground, enable
physics and keep the tab active while running python -m relay_on_me.diagnostics.pose_probe --seconds 30.
No commands, scene writes or cloud physics. Move a twin in the UI during the
window to distinguish a stationary stream from one tracking a moving rover.
"""
import argparse
import json
import logging
import math
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from threading import Lock

from cyberwave.constants import SOURCE_TYPES
from cyberwave.data.state_representation import cartesian_pose_from_direct_payload
from cyberwave.frame_states_contracts import TwinFramePosesPayload
from cyberwave.mqtt import pass_message

from relay_on_me.diagnostics.playground import ASSET, playground_client, prepare


def xyz(position):
    values = tuple(position[k] for k in "xyz")
    if not all(type(v) in (int, float) and math.isfinite(v) for v in values):
        raise ValueError("Invalid coordinates")
    return values


def positions(topic, payload):
    """Keep sources separate. The SDK's merged v0 pose may also update on rotation alone."""
    if topic == "frame_poses":
        frames = TwinFramePosesPayload.model_validate(payload)
        if frames.source_type == "sim":
            for entry in frames.frames:
                if entry.child_frame_id in ("base_footprint", "base_link"):
                    yield topic + "/" + entry.child_frame_id, xyz(entry.pose.position.model_dump())
    elif payload.get("source_type") == "sim":
        if topic == "position":
            yield topic, xyz(payload.get("position", payload))
        elif topic == "pose":
            pose = cartesian_pose_from_direct_payload(payload)
            yield topic, xyz(pose.translation_dict())
        elif topic == "state/kinematics" and (
            payload.get("message_type") or payload.get("branch")
        ) == "cartesian_pose":
            # May be a tool frame, never combine this with base positions.
            yield topic, xyz(payload["cartesian_pose"]["position"])


class Probe:
    def __init__(self):
        self.lock = Lock()
        self.counts = Counter()
        self.samples = defaultdict(list)
        self.last_stamp = {}

    def record(self, name, topic, data, now, retained=False):
        # Count traffic without logging arbitrary topic names, identifiers or payloads.
        if topic not in ("position", "pose", "rotation", "state/kinematics", "frame_poses",
                         "telemetry", "update", "command", "joint", "environment"):
            topic = "other"
        payload = data if isinstance(data, dict) else {}
        src = payload.get("source_type")
        label = f"{name}/{topic} {src if src in SOURCE_TYPES else 'unclassified'}"
        with self.lock:
            if retained:
                self.counts[label + " retained"] += 1
                return
            self.counts[label] += 1
            try:
                for stream, point in positions(topic, payload):
                    key = f"{name}/{stream}"
                    # Measure arrival rates only. Do not mix wall and simulation
                    # clocks, or count duplicate/old stamped samples as new data.
                    if topic == "frame_poses":
                        stamp = (payload["header"].get("stamp") or {}).get("value_nanos")
                    else:
                        stamp = payload.get("timestamp_ms")
                        if stamp is None and "timestamp" in payload:
                            stamp = float(payload["timestamp"]) * 1000
                    if stamp is not None:
                        stamp = int(stamp) if topic == "frame_poses" else float(stamp)
                        if not math.isfinite(stamp):
                            raise ValueError("Invalid timestamp")
                        if stamp <= self.last_stamp.get(key, -math.inf):
                            self.counts[label + " duplicate_or_old"] += 1
                            continue
                        self.last_stamp[key] = stamp
                    self.samples[key].append((now, point))
            except (TypeError, KeyError, ValueError, OverflowError):
                self.counts[label + " invalid"] += 1

    def summary(self):
        with self.lock:
            stats = {}
            for name, samples in self.samples.items():
                start, first = samples[0]
                end, last = samples[-1]
                stats[name] = dict(
                    samples=len(samples), first_xyz=first, last_xyz=last,
                    span_s=round(end - start, 3),
                    arrival_hz=round((len(samples)-1)/(end-start), 2) if end > start else None,
                    max_xy_from_first_m=round(max(math.dist(first[:2], p[:2])
                                                 for _, p in samples), 5),
                )
            return dict(mqtt=dict(self.counts), sim_positions=stats)


def listen(cw, pair, seconds):
    if cw.config.runtime_mode != "simulation" or not cw.config.mqtt_use_tls:
        raise SystemExit("Expected Playground and MQTT over TLS.")
    mqtt = cw.mqtt
    mqtt.connect()
    if not mqtt.connected:
        raise SystemExit("MQTT connection unavailable.")
    probe = Probe()
    topics = {}

    def subscribe(role, group, uid):
        prefix = f"{mqtt.topic_prefix}cyberwave/{group}/{uid}/"
        pattern = prefix + ("#" if group == "twin" else "+")
        topics[f"{role}/{group}"] = pattern

        @pass_message
        def receive(payload, message):
            topic = message.topic.removeprefix(prefix) if group == "twin" else group
            probe.record(role, topic, payload, time.monotonic(), message.retain)

        mqtt.subscribe(pattern, receive, subscriber_key="pose-probe")

    for role, twin in pair.items():
        subscribe(role, "twin", twin.uuid)
        subscribe(role, "joint", twin.uuid)
    subscribe("scene", "environment", pair["Scout"].environment_uuid)
    deadline = time.monotonic() + 4
    while not all(map(mqtt.is_subscribed, topics.values())) and time.monotonic() < deadline:
        time.sleep(0.05)
    print(f"Listening for {seconds}s, {time.strftime('%H:%M:%S')} local time", flush=True)
    time.sleep(seconds)
    unconfirmed = [name for name, t in topics.items() if not mqtt.is_subscribed(t)]
    return dict(seconds=seconds, unconfirmed=unconfirmed,
                disconnects=mqtt.disconnect_count, **probe.summary())


def history(cw, pair, hours):
    """Stored event counts only. Missing history does not rule out transient MQTT feedback."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(hours=hours)
    for role, twin in pair.items():
        rows = cw.twins.api.src_app_api_twins_get_twin_telemetry(
            uuid=twin.uuid, start=start.isoformat(), end=end.isoformat(), limit=1000, order="desc")
        counts = Counter(row.event_type for row in rows.items)
        print(role, "stored events", rows.total, "latest 1000 by type", dict(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=15)
    parser.add_argument("--history-hours", type=int, choices=range(1, 25), metavar="N",
                        help="Also count persisted events over the last N hours (1-24).")
    args = parser.parse_args()
    if not 1 <= args.seconds <= 300:
        parser.error("--seconds must be between 1 and 300")
    cw = playground_client()
    try:
        workspace, = cw.workspaces.list()
        beast = cw.assets.get_by_registry_id(ASSET)
        pair = prepare(cw, workspace, beast, setup=False)
        print(json.dumps(listen(cw, pair, args.seconds), indent=2))
        if args.history_hours:
            history(cw, pair, args.history_hours)
    finally:
        cw.disconnect()


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except Exception as exc:
        print(type(exc).__name__, "status", getattr(exc, "status_code", None))
        raise SystemExit(1) from None
