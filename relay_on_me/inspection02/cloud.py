"""One explicitly authorized, bounded Inspection 02 simulation with State v3."""
import argparse
from datetime import datetime, timezone
import io
import json
import logging
import math
import time

from cyberwave.mqtt import pass_message
from PIL import Image, ImageStat

from relay_on_me import ROOT
from relay_on_me.diagnostics.playground import ASSET, playground_client, prepare
from relay_on_me.local_motion import HZ, ROLES
from .autonomy import FeedbackMission
from .demo import frozen_actor
from .drive import DrivePair
from .mount import configure, exported_mounts, LENS_M
from .publication import published_pair
from .telemetry import PoseGuard
from .warehouse import SCENE


def subscribe(mqtt, pair, guard):
    mqtt.connect()
    topics = []
    for role in ROLES:
        for field in ("position", "rotation"):
            topic = f"{mqtt.topic_prefix}cyberwave/twin/{pair[role].uuid}/{field}"
            topics.append(topic)

            @pass_message
            def receive(payload, message, role=role, field=field, topic=topic):
                if message.topic == topic:
                    guard.receive(role, field, payload, message.retain, time.monotonic())

            mqtt.subscribe(topic, receive, subscriber_key="inspection-pilot")
    until = time.monotonic()+8
    while not (mqtt.connected and all(map(mqtt.is_subscribed, topics))):
        if time.monotonic() >= until:
            raise RuntimeError("Missing MQTT subscriptions")
        time.sleep(.05)


def wait_pair(guard, motors, timeout):
    end = min(motors.deadline, time.monotonic()+timeout)
    while time.monotonic() < end:
        motors.check()
        if not motors.connected():
            raise RuntimeError("MQTT disconnected")
        snapshot = guard.read(time.monotonic())
        if snapshot and snapshot[1] > time.monotonic()+.06:
            return snapshot
        motors.stop()
        time.sleep(.08)
    raise TimeoutError("No current pose pair or wall limit reached")


def camera(env, motors, guard, folder):
    motors.stop()
    panel = "ABC"[len(env.photos)]
    # Allow the cloud camera to update after the last drive request.
    time.sleep(1)
    for attempt in range(6):
        poses, _ = wait_pair(guard, motors, 3)
        if math.dist(poses["Scout"][:2], env.layout.panels[panel]) > .10:
            raise RuntimeError("Scout left inspection point")
        data = motors.robots["Scout"].get_frame(
            format="bytes", source="cloud", sensor_id="front_camera" if attempt < 3 else None)
        if data and data not in env.photos.values():
            with Image.open(io.BytesIO(data)) as img:
                if img.format == "JPEG" and max(ImageStat.Stat(img.convert("RGB")).stddev) > 1:
                    (folder/f"scout_{panel}.jpg").write_bytes(data)
                    print("Camera", panel, len(data), "bytes", flush=True)
                    return data
        time.sleep(.5)
    raise RuntimeError("No distinct cloud JPEG")


def control(env, motors, guard, folder):
    poses, expiry = wait_pair(guard, motors, 20)
    env.start(poses)
    with (folder/"trace.jsonl").open("w", encoding="utf-8", buffering=1) as trace:
        while env.active:
            now = time.monotonic()
            drives = env.drive()
            motors.submit(drives, expiry)
            row = dict(t=env.time, poses=env.poses, drives=drives, links=env.links,
                       events=env.events, expiry_stops=motors.expiries)
            print(json.dumps(row, allow_nan=False), file=trace)
            if env.tick % (5*HZ) == 0:
                print(env.time, {r: [round(x, 3) for x in p] for r,p in env.poses.items()},
                      [v[0] for v in drives.values()], len(env.score.acks), "ACK", flush=True)
            time.sleep(max(0, now+1/HZ-time.monotonic()))
            poses, expiry = wait_pair(guard, motors, 5)
            env.feedback(poses)
    motors.stop()


def stop_instance(manager, scene, sim):
    for attempt in range(3):
        try:
            if not sim.is_terminal:
                sim.stop()
            for _ in range(4):
                active = manager.get_active(scene)
                if active is None or active.simulation_id != sim.simulation_id:
                    return True
                time.sleep(1)
        except Exception:
            time.sleep(1)
    return False


def run(cw, actor, folder, *, layout=None, publication=None, cancel=None):
    if cw.config.runtime_mode != "simulation" or not cw.config.mqtt_use_tls:
        raise RuntimeError("Expected simulation and MQTT/TLS")
    workspace, = cw.workspaces.list()
    if layout is None:
        pair = prepare(cw, workspace, cw.assets.get_by_registry_id(ASSET), False, SCENE)
    else:
        pair = published_pair(cw, workspace, layout, publication)
    scene = pair["Scout"].environment_uuid
    manager = cw.environments.simulations
    pre = manager.preflight(scene, backend="mujoco")
    if not (pre.get("eligible") and pre.get("enabled")):
        raise RuntimeError("MuJoCo unavailable")
    if layout is None:
        cameras = exported_mounts(cw.environments.export_mujoco_scene(scene))
    else:
        configure(cw, pair, LENS_M, layout=layout)
        cameras = dict.fromkeys(ROLES, LENS_M)
    robots = {r: cw.twin(twin_id=pair[r].uuid) for r in ROLES}
    guard = PoseGuard()
    subscribe(cw.mqtt, pair, guard)
    def connected():
        return cw.mqtt.connected and not (cancel and cancel.is_set())
    with FeedbackMission(actor, lambda env: camera(env, motors, guard, folder), layout) as env:
        if manager.get_active(scene) is not None or not connected():
            raise RuntimeError("Busy scene or MQTT unavailable")
        folder.mkdir(parents=True, exist_ok=False)
        if layout is not None:
            (folder/"layout.json").write_text(json.dumps(layout.geometry(), allow_nan=False),
                                               encoding="utf-8")
        print("Starting", folder.name, flush=True)
        start = time.monotonic()
        motors = DrivePair(robots, connected, start+275)
        report = dict(backend="mujoco", policy="state3", radio="synthetic", limit_s=300,
                      camera_link_xyz_m=cameras, outcome="interrupted", stopped=False)
        if layout is not None:
            report.update(geometry_id=publication["geometry_id"], radio_config=layout.spec["radio"])
        if not connected():
            raise RuntimeError("Mission cancelled")
        sim = manager.start(scene, backend="mujoco", duration=300, stream_data=True)
        try:
            if cancel is None:
                sim.wait_until_active(timeout=100)
            else:
                while sim.status != "running":
                    if sim.is_terminal or time.monotonic()-start >= 100 or cancel.wait(.75):
                        raise RuntimeError("Startup interrupted")
                    sim.refresh()
            print("Active", sim.backend, flush=True)
            time.sleep(1)
            with motors:
                control(env, motors, guard, folder)
            report["outcome"] = env.score.outcome
        except Exception as exc:
            report["error"] = type(exc).__name__
            raise
        finally:
            report["stopped"] = stop_instance(manager, scene, sim)
            report.update(wall_s=round(time.monotonic()-start, 2), samples=guard.counts,
                          sent=motors.sent, expiry_stops=motors.expiries)
            if hasattr(env, "score"):
                report.update(elapsed_s=env.time, confirmed=len(env.score.acks),
                              events=env.events, distance_m=env.distance, poses=env.poses)
                for panel, tr in env.transfers.items():
                    if tr.received is not None:
                        (folder/f"base_{panel}.jpg").write_bytes(tr.received)
            print(json.dumps(report), flush=True)
            tmp = folder/"report.tmp"
            tmp.write_text(json.dumps(report, indent=2), encoding="utf-8")
            tmp.replace(folder/"report.json")
        if not report["stopped"] or report["outcome"] != "success":
            raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-billable", required=True, action="store_true")
    parser.parse_args()
    import torch
    torch.set_num_threads(1)
    actor, _ = frozen_actor("state3")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    cw = playground_client()
    try:
        run(cw, actor, ROOT/".dist/runs"/f"pilot-{stamp}")
    finally:
        cw.disconnect()


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except Exception as exc:
        from traceback import extract_tb
        print(type(exc).__name__, [(f.name, f.lineno) for f in extract_tb(exc.__traceback__)])
        raise SystemExit(1) from None
