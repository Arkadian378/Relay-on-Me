"""Relay on Me — Cyberwave Playground setup and checks."""
import argparse
import json
import logging
import math
import os
import time
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import version

from cyberwave import Cyberwave
from dotenv import dotenv_values

from relay_on_me import ROOT

ASSET = "waveshare/ugv-beast"
PROJECT = "Relay on Me"
SCENE = "Relay on Me - Playground"
START_Y = {"Scout": -0.75, "Relay": 0.75}


def resolve(items, name, create=None, **params):
    matches = [item for item in items if item.name == name]
    if len(matches) > 1:
        raise SystemExit(f"Duplicate name: {name}. Check the scene.")
    if matches:
        return matches[0]
    if not create:
        raise SystemExit(f"Missing {name}. Run with --setup first.")
    print("Creating", name, flush=True)
    return create(name=name, **params)


def prepare(cw, workspace, beast, setup, scene_name=SCENE, *, passive=False):
    if passive and setup:
        raise ValueError("Passive monitoring cannot create resources")
    projects = cw.projects.list(workspace_id=workspace.uuid)
    project = resolve(projects, PROJECT, cw.projects.create if setup else None,
                      workspace_id=workspace.uuid)
    scenes = cw.environments.list(project_id=project.uuid)
    scene = resolve(scenes, scene_name, cw.environments.create if setup else None,
                    project_id=project.uuid)
    if scene.project_uuid != project.uuid or (not passive and scene.has_running_simulation):
        raise SystemExit("Unexpected project or active cloud simulation.")
    print(f"https://cyberwave.com/{scene.slug or 'environments/' + scene.uuid}")
    twins = cw.twins.list(environment_id=scene.uuid)
    for role, y in START_Y.items():
        resolve(twins, role, cw.twins.create if setup else None,
                asset_id=beast.uuid, environment_id=scene.uuid,
                position_x=0.0, position_y=y, position_z=0.05, fixed_base=False)
    twins = cw.twins.list(environment_id=scene.uuid)
    pair = {}
    for role in START_Y:
        obj = resolve(twins, role)
        if obj.asset_uuid != beast.uuid or obj.environment_uuid != scene.uuid or obj.fixed_base:
            raise SystemExit(f"Unexpected configuration for {role}.")
        pair[role] = obj
        print(role, "saved xyz:", obj.position_x, obj.position_y, obj.position_z,
              "backends:", obj.supported_simulation_backends)
    if pair["Scout"].uuid == pair["Relay"].uuid:
        raise SystemExit("Expected different twin IDs.")
    return pair


def check_motion(name, active, rest, baseline, before, after):
    """Compare XY readings from the same stream and reject stale feedback."""
    for channel in ("v1", "v0"):
        samples = [s[name][channel] for s in (rest, baseline, before, after)]
        if any(s["xyz"] is None for s in samples):
            continue
        if samples[3]["updates"] <= samples[2]["updates"]:
            continue
        points = [(s["xyz"]["x"], s["xyz"]["y"]) for s in samples]
        drift = math.dist(points[0], points[1])
        delta = math.dist(points[2], points[3])
        tolerance = max(0.01, 3 * drift)
        passed = delta > max(0.05, tolerance) if name == active else delta <= tolerance
        return passed, f"{channel} d={delta:.3f} m, tolerance={tolerance:.3f} m"
    return False, "insufficient fresh pose feedback"


def monitor_topics(mqtt, pair):
    """Count broker messages without recording payloads or credentials."""
    counts = {role: Counter() for role in pair}
    topics = {}
    for role, obj in pair.items():
        for suffix in ("command", "position", "rotation", "pose", "state/kinematics",
                       "frame_poses", "telemetry", "update"):
            topic = f"{mqtt.topic_prefix}cyberwave/twin/{obj.uuid}/{suffix}"
            topics[role, suffix] = topic

            def receive(payload, role=role, suffix=suffix):
                data = payload if isinstance(payload, dict) else {}
                source = data.get("source_type", "?")
                command = data.get("command", "") if suffix == "command" else ""
                counts[role][f"{suffix} {source} {command}".strip()] += 1

            mqtt.subscribe(topic, receive, subscriber_key="relay-monitor")

    def report():
        return {name: dict(counter.copy()) for name, counter in counts.items()}, [
            f"{role}/{suffix}" for (role, suffix), topic in topics.items()
            if not mqtt.is_subscribed(topic)
        ]
    return report


def inspect_scene(cw, pair):
    """Look for alternative simulation channels without dumping their values."""
    for role, obj in pair.items():
        latest = cw.twins.latest_metrics(obj.uuid, mode="simulation")
        print(role, "simulation sensor/channel names:", list(latest.get("values") or {}),
              "last update:", latest.get("last_update"))
        print(role, "controller assigned:", bool(obj.controller_policy_uuid))


def export_scene(cw, pair):
    """Download only the model, without starting a cloud simulation."""
    target = ROOT / ".dist" / "scene.zip"
    target.parent.mkdir(exist_ok=True, parents=True)
    data = cw.environments.export_mujoco_scene(pair["Scout"].environment_uuid)
    target.write_bytes(data)
    print("Scene ZIP:", len(data), "bytes")


def probe(cw, pair, drive, *, output_path=None):
    if cw.config.runtime_mode != "simulation" or not cw.config.mqtt_use_tls:
        raise SystemExit("Expected simulation mode and MQTT over TLS.")
    robots = {role: cw.twin(twin_id=obj.uuid) for role, obj in pair.items()}
    cw.mqtt.connect()
    print("MQTT connected:", cw.mqtt.connected, flush=True)
    if not cw.mqtt.connected:
        raise SystemExit("No MQTT connection.")
    report = monitor_topics(cw.mqtt, pair)
    views = {}
    updates = {}
    subscriptions = []
    for role, twin in robots.items():
        views[role] = {}
        for channel in ("v0", "v1"):
            key = (role, channel)
            updates[key] = 0
            view = twin.pose.get(version=channel, timeout=0)
            views[role][channel] = view

            def on_update(pose, key=key):
                if pose is not None:
                    updates[key] += 1

            subscriptions.append(view.on_update(on_update))
    time.sleep(2)
    log = ROOT / ".dist" / "runs"
    log.mkdir(exist_ok=True, parents=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = output_path or log / f"playground-{stamp}.jsonl"
    print("Log:", path.relative_to(ROOT))
    start = time.monotonic()

    def snapshot(phase):
        state = {}
        for role, sources in views.items():
            state[role] = {v: {"xyz": view.translation_dict(), "updates": updates[role, v]}
                           for v, view in sources.items()}
        messages, pending = report()
        record = dict(phase=phase, elapsed_s=round(time.monotonic()-start, 3),
                      sdk=version("cyberwave"), poses=state, mqtt=messages, pending=pending)
        with path.open("a", encoding="utf-8") as out:
            print(json.dumps(record), file=out)
        print(phase, state, flush=True)
        print("MQTT counts:", messages, "unconfirmed subscriptions:", pending, flush=True)
        return state

    rest = snapshot("rest")
    time.sleep(1)
    baseline = snapshot("baseline")
    before = baseline
    if not drive:
        return
    valid = True
    for role, twin in robots.items():
        try:
            twin.locomotion.move_forward(0.2, duration=1.0)  # SDK sends stop at burst end
        except BaseException:
            twin.locomotion.stop()
            raise
        time.sleep(1.5)
        after = snapshot(f"after {role}")
        for name in robots:
            passed, detail = check_motion(name, role, rest, baseline, before, after)
            print(f"{name} {detail}, pass={passed}")
            valid &= passed
        before = after
    if not valid:
        raise SystemExit("Motion not confirmed. Check Playground and pose feedback.")


def playground_client():
    key = os.getenv("CYBERWAVE_API_KEY") or dotenv_values(
        ROOT / ".env", encoding="utf-8-sig", interpolate=False
    ).get("CYBERWAVE_API_KEY")
    if not key:
        raise SystemExit("Set CYBERWAVE_API_KEY in .env or your environment.")
    cw = Cyberwave(api_key=key)
    cw.affect("playground")
    return cw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup", action="store_true", help="Create missing scene resources.")
    parser.add_argument("--listen", action="store_true", help="Read simulation pose streams.")
    parser.add_argument("--drive", action="store_true", help="Test each rover in Playground.")
    parser.add_argument("--inspect", action="store_true", help="Inspect simulation channels.")
    parser.add_argument("--export", action="store_true", help="Export scene for local MuJoCo.")
    args = parser.parse_args()
    cw = playground_client()
    try:
        spaces = cw.workspaces.list()
        print("Workspaces:", len(spaces))
        if len(spaces) != 1:
            raise SystemExit("Use an API key scoped to one workspace.")
        beast = cw.assets.get_by_registry_id(ASSET)
        if not beast:
            raise SystemExit("UGV Beast not found in catalog.")
        print(ASSET, beast.name, beast.supported_simulation_backends, "fixed:", beast.fixed_base)
        print("Locomotion:", beast.capabilities.get("can_locomote"),
              beast.capabilities.get("locomotion_mode"))
        pair = prepare(cw, spaces[0], beast, args.setup)
        if args.export:
            export_scene(cw, pair)
        if args.inspect:
            inspect_scene(cw, pair)
        if args.listen or args.drive:
            probe(cw, pair, args.drive)
    finally:
        cw.disconnect()


if __name__ == "__main__":
    logging.disable(logging.WARNING)
    try:
        main()
    except Exception as exc:
        print(type(exc).__name__, "status:", getattr(exc, "status_code", None))
        raise SystemExit(1) from None
