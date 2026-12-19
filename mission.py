"""Inspection 01. Drive the exported Cyberwave scene and transmit one camera image."""
import argparse
import hashlib
import io
import json
import math
import random
from datetime import datetime, timezone

import mujoco as mj
import numpy as np
from PIL import Image

from local_motion import RADIUS, ROOT, load_scene
from radio import Channel, ReactiveRelay, Transfer
from replay import build_replay
from warehouse import ARCHIVE, BASE, ELBOW, POI, WALLS

METHODS = ("direct", "parked", "corner", "reactive")
HZ = 10
DEADLINE = 65


def pose(data, prefix):
    body = data.body(prefix + "base_footprint")
    return (*map(float, body.xpos[:2]), math.atan2(body.xmat[3], body.xmat[0]))


def steer(data, role, speed, differential=0.0):
    for i in range(4):
        delta = -differential if i < 2 else differential
        data.actuator(f"{role}_drive_{i}").ctrl[0] = (speed + delta) / RADIUS


def scout_command(state, xyh):
    x, y, heading = xyh
    if state == "approach" and x >= ELBOW[0] - 0.02:
        state = "turn"
    if state == "turn" and abs(math.pi/2 - heading) < 0.015:
        state = "inspect"
    if state == "inspect" and math.dist((x, y), POI) < 0.055:
        state = "hold"
    if state == "hold":
        return state, 0.0, 0.0
    if state == "turn":
        error = math.pi/2 - heading
        # A low differential stalls against lateral tyre friction near the target.
        return state, 0.0, math.copysign(min(0.15, max(0.115, 0.62*abs(error))), error)
    target = ELBOW if state == "approach" else POI
    error = math.atan2(target[1]-y, target[0]-x) - heading
    speed = min(0.39, 3*math.dist((x, y), target))
    return state, speed, max(-0.12, min(0.12, error*0.31))


def capture(renderer, data, prefix):
    renderer.update_scene(data, camera=prefix + "front_camera")
    rgb = renderer.render()
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, "JPEG", quality=86)
    return buf.getvalue()


def verify_layout(model, data):
    boxes = [(i, data.geom_xpos[i], model.geom_size[i]*2) for i in range(model.ngeom)
             if model.geom_type[i] == mj.mjtGeom.mjGEOM_BOX]
    for name, (x, y, w, d, h) in WALLS.items():
        if not any(np.allclose(pos, [x, y, h/2]) and np.allclose(size, [w, d, h])
                   for _, pos, size in boxes):
            raise ValueError(f"{name}: radio map and export differ. Re-export Inspection 01.")


def run(model, prefixes, renderer, method, seed, folder, channel):
    data = mj.MjData(model)
    if method == "corner":
        data.joint(prefixes["Relay"] + "spawn").qpos[0] = 3.55
    step_count = round(1 / (HZ * model.opt.timestep))
    mj.mj_step(model, data, nstep=step_count*HZ)
    mj.mj_forward(model, data)
    verify_layout(model, data)
    controller = ReactiveRelay()
    rng = random.Random(seed)
    state, transfer = "approach", None
    rows, events = [], {}
    floor = model.body("cyberwave_ground_plane").id
    path_m = {"Scout": 0.0, "Relay": 0.0}
    previous = {}
    shots = {}
    stopped = 0
    for tick in range(DEADLINE*HZ + 1):
        t = tick/HZ
        poses = {r: pose(data, prefix) for r, prefix in prefixes.items()}
        for r, current in poses.items():
            path_m[r] += math.dist(previous.get(r, current)[:2], current[:2])
        previous = poses
        scout, relay = poses["Scout"], poses["Relay"]
        links = {edge: channel.link(a, b) for edge, a, b in (
            ("sr", scout[:2], relay[:2]), ("rb", relay[:2], BASE), ("sb", scout[:2], BASE))}
        heard_s = rng.random() < links["sr"]["p"]
        heard_b = rng.random() < links["rb"]["p"]
        relay_v = controller.command(heard_s, heard_b, relay[0]) if method == "reactive" else 0
        if relay_v:
            events.setdefault("relay_started", t)
        state, scout_v, differential = scout_command(state, scout)
        if state == "turn":
            events.setdefault("turn", t)
        if state == "inspect" and scout[1] > 2.4 and "approach" not in shots:
            shots["approach"] = capture(renderer, data, prefixes["Scout"])
        if state == "hold":
            stopped += 1
        if stopped == 4:
            if math.dist(scout[:2], POI) > 0.10:
                raise RuntimeError("Scout missed inspection radius.")
            shots["scout"] = capture(renderer, data, prefixes["Scout"])
            transfer = Transfer(shots["scout"], method != "direct", seed + 1000)
            events["capture"] = t
        if transfer and stopped > 4:
            had_data = bool(transfer.base)
            event = transfer.advance(links)
            if not had_data and transfer.base:
                events["first_chunk"] = t
            if event in ("received", "confirmed", "drop"):
                events.setdefault(event, t)
        rows.append(dict(t=t, scout=scout, relay=relay, state=state,
                         heard_s=heard_s, heard_b=heard_b, links=links,
                         relay_v=relay_v, scout_v=scout_v, differential=differential,
                         delivered=len(transfer.base) if transfer else 0,
                         acked=transfer.seq if transfer else 0))
        if (transfer and transfer.confirmed) or tick == DEADLINE*HZ:
            break
        steer(data, "Scout", scout_v, differential)
        steer(data, "Relay", relay_v)
        mj.mj_step(model, data, nstep=step_count)
        mj.mj_forward(model, data)
        for contact in data.contact:
            bodies = model.geom_bodyid[contact.geom]
            if floor not in bodies:
                raise RuntimeError(f"Unexpected contact at {t}s: {bodies}")
    if transfer and transfer.received is not None:
        shots["base"] = transfer.received
        if shots["base"] != shots["scout"]:
            raise RuntimeError("Received image is not the captured photo.")
    summary = dict(method=method, seed=seed, events=events, elapsed_s=t,
                   radio=vars(channel), hz=HZ, deadline_s=DEADLINE, mujoco=mj.__version__,
                   success=bool(transfer and transfer.confirmed),
                   distance_m=path_m, chunks=len(transfer.chunks) if transfer else 0,
                   attempts=transfer.attempts if transfer else 0,
                   drops=transfer.drops if transfer else 0,
                   bytes_at_base=len(shots.get("base", b"")),
                   sha256={k: hashlib.sha256(v).hexdigest() for k, v in shots.items()})
    folder.mkdir(exist_ok=True, parents=True)
    for name, photo in shots.items():
        (folder/f"{name}.jpg").write_bytes(photo)
    (folder/"summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with (folder/"trace.jsonl").open("w", encoding="utf-8") as file:
        for row in rows:
            print(json.dumps(row, allow_nan=False), file=file)
    print(method, events, "success", summary["success"], "end", t,
          "scout", np.round(scout, 3), "relay", np.round(relay, 3), flush=True)
    return summary, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=(*METHODS, "all"), default="all")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    model, prefixes = load_scene(ARCHIVE)
    channel = Channel(tuple(WALLS.values()))
    # Keep the exported camera geometry. Increase ambient light in the unlit warehouse.
    model.vis.headlight.ambient[:] = 0.55
    model.vis.headlight.diffuse[:] = 0.68
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = ROOT / ".dist" / "inspection" / f"{args.seed}-{stamp}"
    folder.mkdir(parents=True, exist_ok=False)
    print("Results:", folder.relative_to(ROOT), flush=True)
    methods = METHODS if args.method == "all" else (args.method,)
    with mj.Renderer(model, height=480, width=640) as renderer:
        for method in methods:
            run(model, prefixes, renderer, method, args.seed, folder/method, channel)
    build_replay(folder)


if __name__ == "__main__":
    main()
