"""One bounded, billable MuJoCo test on Inspection 02. No persistent scene edits."""
import argparse
import io
import json
import logging
import time
from datetime import datetime, timezone
from importlib.metadata import version

from PIL import Image, ImageStat
from cyberwave.mqtt import pass_message

from relay_on_me import ROOT
from relay_on_me.diagnostics.playground import ASSET, playground_client, prepare, probe
from relay_on_me.diagnostics.pose_probe import Probe
from relay_on_me.inspection02.warehouse import SCENE


def frame(scout, folder, phase):
    for attempt in range(6):
        try:
            data = scout.get_frame(format="bytes", source="cloud", sensor_id="front_camera")
            if not data and attempt >= 2:
                data = scout.get_frame(format="bytes", source="cloud")
            if data:
                with Image.open(io.BytesIO(data)) as img:
                    spread = ImageStat.Stat(img.convert("RGB")).stddev
                    print(phase, img.format, img.mode, img.size, "stddev", spread, flush=True)
                    if max(spread) > 1:
                        (folder / f"{phase}.jpg").write_bytes(data)
                        return True
        except Exception as exc:
            print("Frame", type(exc).__name__, flush=True)
        time.sleep(1)
    return False


def subscribe(mqtt, pair, tracker):
    mqtt.connect()
    if not mqtt.connected:
        raise SystemExit("MQTT unavailable")
    for role, twin in pair.items():
        prefix = f"{mqtt.topic_prefix}cyberwave/twin/{twin.uuid}/"

        @pass_message
        def receive(payload, message, role=role, prefix=prefix):
            tracker.record(role, message.topic.removeprefix(prefix), payload,
                           time.monotonic(), message.retain)

        # Avoid backlogs from high-volume unrelated telemetry and sensor streams.
        for suffix in ("position", "rotation", "command"):
            mqtt.subscribe(prefix + suffix, receive, subscriber_key="cloud-probe")


def run(cw, monitor):
    w, = cw.workspaces.list()
    pair = prepare(cw, w, cw.assets.get_by_registry_id(ASSET), False, SCENE)
    env = pair["Scout"].environment_uuid
    mgr = cw.environments.simulations
    if cw.config.runtime_mode != "simulation" or not cw.config.mqtt_use_tls:
        raise SystemExit("Expected simulation and MQTT/TLS.")
    pre = mgr.preflight(env, backend="mujoco")
    if not (pre.get("enabled") and pre.get("eligible")):
        raise SystemExit("MuJoCo unavailable for Inspection 02.")
    scout = cw.twin(twin_id=pair["Scout"].uuid)
    tracker = Probe()
    subscribe(monitor.mqtt, pair, tracker)
    folder = ROOT / ".dist" / "runs" / datetime.now(timezone.utc).strftime("cloud-%Y%m%dT%H%M%SZ")
    folder.mkdir(parents=True, exist_ok=False)
    print("Output", folder.relative_to(ROOT), flush=True)
    if mgr.get_active(env) is not None:
        raise SystemExit("Existing run, leaving it untouched.")
    start = time.monotonic()
    sim = mgr.start(env, backend="mujoco", duration=300, stream_data=True)
    report = dict(sdk=version("cyberwave"), backend="mujoco", limit_s=300)
    try:
        print("Initial status", sim.status, flush=True)
        sim.wait_until_active(timeout=120)
        print("Running", sim.backend, flush=True)
        report["before"] = frame(scout, folder, "before")
        try:
            probe(cw, pair, True, output_path=folder/"motion.jsonl")
            report["motion"] = True
        except SystemExit as exc:
            report["motion"] = False
            print(str(exc), flush=True)
        report["after"] = frame(scout, folder, "after")
        if report["before"] and report["after"]:
            report["different"] = (folder/"before.jpg").read_bytes() != (folder/"after.jpg").read_bytes()
    finally:
        try:
            if not sim.is_terminal:
                sim.stop()
            report["elapsed_wall_s"] = round(time.monotonic() - start, 2)
            for _ in range(6):
                active = mgr.get_active(env)
                if active is None or active.simulation_id != sim.simulation_id:
                    break
                time.sleep(2)
            report["still_active"] = active is not None and active.simulation_id == sim.simulation_id
            if report["still_active"]:
                sim.stop()
                report["still_active"] = not sim.refresh().is_terminal
        finally:
            report.update(tracker.summary())
            print(json.dumps(report, indent=2), flush=True)
            (folder/"report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            with tracker.lock:
                samples = {key: [(round(t-start, 5), p) for t, p in rows]
                           for key, rows in tracker.samples.items()}
            (folder/"poses.json").write_text(json.dumps(samples), encoding="utf-8")
    if report["still_active"]:
        raise SystemExit("Stop not confirmed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-billable", action="store_true", required=True,
                        help="Start a single cloud simulation with a 300 s server limit.")
    parser.parse_args()
    logging.disable(logging.CRITICAL)
    cw, monitor = playground_client(), playground_client()
    try:
        run(cw, monitor)
    except Exception as exc:
        print(type(exc).__name__, getattr(exc, "status_code", None))
        raise SystemExit(1) from None
    finally:
        monitor.disconnect()
        cw.disconnect()
