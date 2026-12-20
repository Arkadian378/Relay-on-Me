"""Reproduce the two-rover motion test on a local Cyberwave export.

The exported controller uses a hosted kinematic bridge. For offline MuJoCo
we add approximate wheel contacts and velocity servos in memory only.
This script neither connects to Playground nor estimates its actual poses.
"""
import argparse
import io
import json
import math
import zipfile
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np
from PIL import Image

from relay_on_me import ROOT

HZ = 10
RADIUS = 0.04  # metres, provisional (not a calibrated Beast model)
SPEED = 0.2
ROLES = ("Scout", "Relay")


def load_scene(path):
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read("simulation_policy_manifest.json"))
        scene = ET.fromstring(archive.read("mujoco_scene.xml"))
        assets = {k: archive.read(k) for k in archive.namelist() if k.startswith("assets/")}

    prefixes = {}
    actuators = scene.find("actuator")
    for role in ROLES:
        policy, = [p for p in manifest["policies"] if p["twin_name"] == role]
        if (policy["asset_registry_id"] != "waveshare/ugv-beast" or
                policy["adapter"] != "cmd_vel_bridge"):
            raise ValueError(f"{role}: expected Beast with cmd_vel_bridge.")
        prefix = policy["twin_uuid"].replace("-", "") + "__"
        prefixes[role] = prefix
        body = scene.find(f"worldbody/body[@name='{prefix}base_footprint']")
        if body is None:
            raise ValueError(f"{role}: missing base.")
        wheels = [b for b in body.iter("body") if b.get("name", "").endswith("_wheel")]
        if len(wheels) != 4 or any(b.find("geom") is not None for b in wheels):
            raise ValueError(f"{role}: wheel geometry changed. Review the local model.")
        for i, wheel in enumerate(wheels):
            joint = wheel.find("joint")
            joint.set("armature", "0.00015")
            ET.SubElement(wheel, "geom", type="cylinder", size=f"{RADIUS} 0.015",
                          quat="0.707107 0.707107 0 0", friction="0.9 0.005 0.0001", group="3")
            ET.SubElement(actuators, "velocity", name=f"{role}_drive_{i}",
                          joint=joint.get("name"), kv="0.1", forcerange="-0.1 0.1")
    model = mj.MjModel.from_xml_string(ET.tostring(scene, encoding="unicode"), assets)
    return model, prefixes


def pose(data, prefix):
    body = data.body(prefix + "base_footprint")
    return (*map(float, body.xpos[:2]), math.atan2(body.xmat[3], body.xmat[0]))


def steer(data, role, speed, differential=0.0):
    for i in range(4):
        delta = -differential if i < 2 else differential
        data.actuator(f"{role}_drive_{i}").ctrl[0] = (speed + delta) / RADIUS


def capture(renderer, data, prefix):
    renderer.update_scene(data, camera=prefix + "front_camera")
    rgb = renderer.render()
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, "JPEG", quality=86)
    return buf.getvalue()


def trial(model, prefixes, order, log):
    data = mj.MjData(model)
    steps = round(1 / model.opt.timestep)

    def positions():
        return {r: data.body(prefixes[r] + "base_footprint").xpos[:2].copy() for r in ROLES}

    def step(active=None):
        data.ctrl[:] = 0
        if active:
            for i in range(4):
                data.actuator(f"{active}_drive_{i}").ctrl[0] = SPEED / RADIUS
        for _ in range(10):
            mj.mj_step(model, data, nstep=steps // 10)
            mj.mj_forward(model, data)
            record = {"order": order, "active": active, "time_s": data.time,
                      "xy_m": {r: xy.tolist() for r, xy in positions().items()}}
            print(json.dumps(record, allow_nan=False), file=log)
        return positions()

    rest = step()
    before = step()
    drift = {r: math.dist(rest[r], before[r]) for r in ROLES}
    if max(drift.values()) > 0.01:
        raise RuntimeError("Initial drift exceeds 1 cm.")
    for active in order:
        step(active)
        after = step()  # braking and settling
        for role in ROLES:
            delta = after[role] - before[role]
            print(f"{active} active | {role}: dx={delta[0]:.6f} dy={delta[1]:.6f} m")
            expected = np.array([SPEED, 0.0]) if role == active else np.zeros(2)
            tolerance = 0.03 if role == active else max(0.01, 3 * drift[role])
            if not np.linalg.norm(delta - expected) <= tolerance:
                raise RuntimeError(f"{role}: displacement outside tolerance")
        before = after
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", action="store_true", help="Check Scout RGB rendering.")
    args = parser.parse_args()
    model, prefixes = load_scene(ROOT / ".dist" / "scene.zip")
    log_dir = ROOT / ".dist" / "runs"
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = log_dir / f"local-{stamp}.jsonl"
    print(f"Local MuJoCo {mj.__version__}, approximate wheels. Log: {path.name}")
    with path.open("w", encoding="utf-8") as log:
        for order in (ROLES, ROLES[::-1]):
            data = trial(model, prefixes, order, log)
    if args.camera:
        with mj.Renderer(model, height=240, width=320) as renderer:
            renderer.update_scene(data, camera=prefixes["Scout"] + "front_camera")
            frame = renderer.render()
            if frame.shape != (240, 320, 3) or np.ptp(frame) == 0:
                raise RuntimeError("No usable RGB frame.")
            print("Local Scout front camera: 320 x 240 RGB, nonuniform frame")


if __name__ == "__main__":
    main()
