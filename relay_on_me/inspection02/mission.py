"""Run Inspection 02 locally. No network connection or hosted simulator required."""
import argparse
import hashlib
import json
import math
import random
from datetime import datetime, timezone

import mujoco as mj
import numpy as np

from relay_on_me import ROOT
from relay_on_me.local_motion import HZ, capture, load_scene, pose, steer
from relay_on_me.radio import Channel, Transfer
from relay_on_me.inspection02.camera import LENS_M, NEAR_M, configure_camera, inspection_frame
from relay_on_me.inspection02.physics import WHEEL_TORQUE_NM, configure_drive
from relay_on_me.inspection02.peer import LocalState, PeerNetwork
from relay_on_me.inspection02.replay import build_replay
from relay_on_me.inspection02.warehouse import ARCHIVE, BASE, PANELS, WALLS, boxes, offline_scene

DEADLINE = 180
METHODS = ("direct", "return", "fixed", "deploy", "reactive")
VIA_RELAY = {"fixed", "deploy", "reactive"}
LANE_Y = 0.75
MAX_X = 8.5
DWELL = 16


def calibrate(channel, layout=None):
    """Return the X coordinate for legacy callers. V2 stores a calibrated XY pair."""
    if layout and layout.perimeter:
        return layout.fixed_xy[0]
    base = layout.base if layout else BASE
    panels = layout.panels if layout else PANELS
    def score(i):
        point = (i / 10, LANE_Y)
        backhaul = channel.link(point, base)["p"]
        p = [(backhaul * channel.link(target, point)["p"])**2 for target in panels.values()]
        # Approximate service time for a nominal 15-fragment image.
        # A and B allow retries on departure. At C the Scout stays put.
        service = [6 / max(v, 1e-12) for v in p]
        wait = sum(min(t, DWELL) for t in service[:-1]) + service[-1]
        return -wait, sum(p), -i

    i = max(range(int((layout.max_x if layout else MAX_X) * 10) + 1), key=score)
    return i / 10


class Radio:
    """Synthetic Gaussian shadowing with a 2 s correlation time on each link."""
    def __init__(self, channel, seed, sigma, loss, base=BASE):
        self.channel = channel
        self.base = base
        self.rng = random.Random(seed + 500)
        self.sigma, self.loss = sigma, loss
        self.rho = math.exp(-1 / (2 * HZ))
        self.shadow = {k: self.rng.gauss(0, sigma) for k in ("sr", "rb", "sb")}

    def sample(self, scout, relay):
        links = {}
        for edge, a, b in (("sr", scout, relay), ("rb", relay, self.base), ("sb", scout, self.base)):
            link = self.channel.link(a, b)
            self.shadow[edge] = (self.rho * self.shadow[edge]
                                 + math.sqrt(1-self.rho**2) * self.rng.gauss(0, self.sigma))
            link["dbm"] = round(link["dbm"] + self.shadow[edge], 3)
            z = (self.channel.midpoint_dbm - link["dbm"]) / self.channel.slope_db
            link["p"] = (1 - self.loss) / (1 + math.exp(min(z, 700)))
            links[edge] = link
        return links


class Probe:
    """Search east along the lane using only received beacons and own X."""
    def __init__(self):
        self.hits = self.misses = 0
        self.moving = False

    def command(self, scout_heard, base_heard, x, max_x=MAX_X):
        self.hits = self.hits + 1 if scout_heard else 0
        self.misses = 0 if scout_heard else self.misses + 1
        if self.misses >= 5:
            self.moving = True
        elif self.hits >= 4:
            self.moving = False
        return 0.36 if self.moving and base_heard and x < max_x else 0.0


def command(state, xyh, target):
    """Drive the Scout down an aisle, then reverse to the common access corridor."""
    x, y, theta = xyh
    tx, ty = target
    if state in ("south", "east"):
        error = (-math.pi/2 if state == "south" else 0) - theta
        if abs(error) < 0.012:
            return ("approach" if state == "south" else "cruise"), 0, 0
        return state, 0, math.copysign(min(0.18, max(0.115, abs(error)*0.7)), error)
    if state == "cruise":
        dx, dy = tx - x, -0.75 - y
        remaining, next_state = dx, "south"
    elif state == "approach":
        dx, dy = tx - x, ty - y
        remaining, next_state = -dy, "hold"
    elif state == "reverse":
        dx, dy = x - tx, y + 0.75
        remaining, next_state = -dy, "east"
    else:
        return state, 0, 0
    if remaining <= 0.026:
        return next_state, 0, 0
    error = math.atan2(dy, dx) - theta
    speed = min(0.46, 3 * remaining)
    return state, (-speed if state == "reverse" else speed), max(-0.15, min(0.15, error*0.42))


class RouteFollower:
    """Back out to the lane in v1, or just to the previous approach point in v2."""
    def __init__(self, routes, planar=False):
        self.routes = routes
        self.planar = planar
        self.index = 0

    def command(self, state, pose_now, name):
        if state in ("hold", "parked"):
            return state, 0, 0
        reverse = state == "reverse"
        points = self.routes[name]
        x, y, theta = pose_now
        tx, ty = points[self.index]
        dx, dy = tx-x, ty-y
        distance = math.hypot(dx,dy)
        if distance <= .037:
            if reverse and self.index == (len(points)-2 if self.planar else 0):
                self.index = 0
                return "east", 0, 0
            if not reverse and self.index == len(points)-1:
                self.index -= 1
                return "hold", 0, 0
            self.index += -1 if reverse else 1
            return ("reverse" if reverse else "approach"), 0, 0
        error = math.atan2(dy,dx)-theta-(math.pi if reverse else 0)
        error = math.atan2(math.sin(error),math.cos(error))
        if abs(error) > .085:
            return state, 0, math.copysign(min(.30,max(.105,1.3*abs(error))),error)
        speed = min(.46,3*distance)
        return state, (-speed if reverse else speed), error*.65


class RelayFollower:
    """Drive to the fixed site, or probe successive sites when either hop goes quiet."""
    def __init__(self, layout, reactive):
        self.layout = layout
        self.reactive = reactive
        self.hits = self.misses = self.site = 0
        self.moving = not reactive
        self.follower = RouteFollower({"relay":layout.deploy})

    def command(self, pose_now, heard):
        if self.reactive:
            self.hits = self.hits+1 if all(heard) else 0
            self.misses = 0 if all(heard) else self.misses+1
            if self.hits>=4:
                self.moving = False
            if self.misses>=5:
                self.moving = True
        if not self.moving:
            return 0,0
        state,v,turn = self.follower.command("approach",pose_now,"relay")
        if state=="hold":
            if self.reactive:
                probes = self.layout.probes
                here = probes[self.site]
                self.site = (self.site+1)%len(probes)
                self.follower = RouteFollower({"relay":self.layout.grid.path(here,probes[self.site])})
                self.misses = 0
            self.moving = False
        return min(.36,v),turn


def verify_scene(model, data, layout=None):
    cuboids = [(data.geom_xpos[i], model.geom_size[i] * 2) for i in range(model.ngeom)
               if model.geom_type[i] == mj.mjtGeom.mjGEOM_BOX]
    for name, pos, size, _ in (layout.boxes if layout else boxes()):
        if not any(np.allclose(p, pos) and np.allclose(s, size) for p, s in cuboids):
            raise ValueError(f"{name} missing or misplaced. Check the Inspection 02 export.")


class Coverage:
    """Track weak radio intervals without retaining an episode of link samples."""
    def __init__(self, via_relay, threshold):
        self.edges = ("sr", "rb") if via_relay else ("sb",)
        self.threshold = threshold
        self.count = self.outages = self.current = self.longest = 0

    def advance(self, links):
        weak = any(links[k]["dbm"] < self.threshold for k in self.edges)
        self.count += 1
        self.outages += weak
        self.current = self.current + 1 if weak else 0
        self.longest = max(self.longest, self.current)

    def summary(self):
        return dict(below_threshold_s=self.outages/HZ, longest_below_threshold_s=self.longest/HZ,
                    above_threshold_fraction=1-self.outages/self.count if self.count else None)


def coverage(samples, via_relay, threshold):
    """Time below the median reception threshold, distinct from observed packet loss."""
    tracker = Coverage(via_relay, threshold)
    for links in samples:
        tracker.advance(links)
    return tracker.summary()


def run(model, prefixes, renderer, method, args, channel, fixed_x, folder, layout=None, observe=None):
    depart = method == "return" or args.depart
    configure_drive(model)
    configure_camera(model, prefixes)
    data = mj.MjData(model)
    planar = bool(layout and layout.perimeter)
    if planar:
        layout.place(data,prefixes,method=="fixed")
    elif method == "fixed":
        data.joint(prefixes["Relay"] + "spawn").qpos[0] = fixed_x
    steps = round(1 / (HZ * model.opt.timestep))
    mj.mj_step(model, data, nstep=steps*HZ)
    mj.mj_forward(model, data)
    verify_scene(model, data, layout)
    floor = model.body("cyberwave_ground_plane").id
    rng = random.Random(args.seed)
    radio = Radio(channel, args.seed, args.sigma, args.loss, layout.base if layout else BASE)
    targets = layout.panels if layout else PANELS
    follower = RouteFollower(layout.routes,planar) if layout else None
    home = RouteFollower({"home":layout.home}) if planar else None
    mobile = RelayFollower(layout,method=="reactive") if planar and method in ("reactive","deploy") else None
    probe = Probe()
    peers = PeerNetwork(args.seed, HZ) if method in VIA_RELAY else None
    folder.mkdir()
    panels = list(targets)
    state, index, wait = "cruise", 0, 0
    transfers, photos, events = {}, {}, {}
    distance = {"Scout": 0.0, "Relay": 0.0}
    samples = []
    previous = {}
    outcome = "timeout"
    with (folder/"trace.jsonl").open("w", encoding="utf-8") as log:
        for tick in range(DEADLINE*HZ + 1):
            t = tick/HZ
            poses = {r: pose(data, prefix) for r, prefix in prefixes.items()}
            for r, current in poses.items():
                distance[r] += math.dist(previous.get(r, current)[:2], current[:2])
            previous = poses
            scout, relay = poses["Scout"], poses["Relay"]
            links = radio.sample(scout[:2], relay[:2])
            samples.append(links)
            heard = [rng.random() < links[k]["p"] for k in ("sr", "rb")]
            relay_v = relay_turn = 0
            if mobile:
                relay_v,relay_turn = mobile.command(relay,heard)
            elif method == "reactive":
                relay_v = probe.command(*heard, relay[0], layout.max_x if layout else MAX_X)
            elif method == "deploy":
                relay_v = min(0.36, max(0, 3*(fixed_x-relay[0])))

            # A single outstanding fragment. Keep retrying older photos while driving.
            pending = next((k for k, tr in transfers.items() if not tr.confirmed), None)
            if pending:
                tr = transfers[pending]
                event = tr.advance(links)
                if event == "received":
                    if tr.received != photos[pending]:
                        raise RuntimeError("Transferred image differs from source")
                    (folder/f"base_{pending}.jpg").write_bytes(tr.received)
                    events[pending]["received"] = t
                elif event == "confirmed":
                    events[pending].update(confirmed=t, latency_s=round(t-events[pending]["capture"], 1),
                                           ack_at_panel=math.dist(scout[:2], targets[pending]) <= 0.10)
            name = panels[index]
            target = targets[name]
            previous_state = state
            if state == "returning":
                phase,speed,differential = home.command("approach",scout,"home")
                if phase=="hold":
                    state = "parked"
            elif follower:
                state, speed, differential = follower.command(state, scout, name)
            else:
                state, speed, differential = command(state, scout, target)
            if state == "hold":
                wait += 1
                if wait == 4:
                    if math.dist(scout[:2], target) > 0.10:
                        raise RuntimeError(f"Missed panel {name} at {scout}")
                    shutter = inspection_frame if planar else capture
                    photo = shutter(renderer, data, prefixes["Scout"])
                    if photo in photos.values():
                        raise RuntimeError("Repeated photo")
                    photos[name] = photo
                    (folder/f"scout_{name}.jpg").write_bytes(photo)
                    transfers[name] = Transfer(photo, method in VIA_RELAY, args.seed + 1000 + index)
                    events[name] = dict(capture=t, bytes=len(photo), sha256=hashlib.sha256(photo).hexdigest())
                if name in transfers and (depart or
                        (index < len(panels)-1 and (transfers[name].confirmed or wait >= 4 + DWELL*HZ))):
                    state, wait = "reverse", 0
            if state == "east" and previous_state == "reverse":
                if index + 1 < len(panels):
                    index += 1
                else:
                    state = "returning" if planar else "parked"
            progress = {k: [len(tr.base), tr.seq, len(tr.chunks)] for k, tr in transfers.items()}
            row = dict(t=t, scout=scout, relay=relay, state=state, panel=name, links=links,
                       heard=heard, relay_v=relay_v, scout_v=speed, differential=differential,
                       progress=progress)
            if planar:
                row["relay_differential"] = relay_turn
            if peers:
                # Preserve the beacon-only baseline. Coordination datagrams have
                # their own random stream and never modify photo delivery.
                confirmed = sum(tr.confirmed for tr in transfers.values())
                row["peers"] = peers.advance(tick, links["sr"],
                    LocalState(scout, state, last_base_ack_seq=confirmed or None,
                               mission_progress=f"{panels[index]} · {len(transfers)}/3 captured"),
                    LocalState(relay, "advance" if relay_v else "turn" if relay_turn else "hold",
                               base_dbm=links["rb"]["dbm"] if heard[1] else None))
            print(json.dumps(row, allow_nan=False), file=log)
            if observe:
                observe(row, events)
            if any(floor not in model.geom_bodyid[c.geom] for c in data.contact):
                outcome = "collision"
                break
            if len(transfers) == len(panels) and all(tr.confirmed for tr in transfers.values()):
                outcome = "success"
                break
            if tick < DEADLINE*HZ:
                steer(data, "Scout", speed, differential)
                steer(data, "Relay", relay_v, relay_turn)
                mj.mj_step(model, data, nstep=steps)
                mj.mj_forward(model, data)
    for k, tr in transfers.items():
        events[k].update(attempts=tr.attempts, drops=tr.drops, chunks=len(tr.chunks))
    summary = dict(method=method, seed=args.seed, outcome=outcome, events=events, elapsed_s=t,
                   depart_immediately=depart,
                   deadline_s=DEADLINE, distance_m=distance, fixed_x=fixed_x, hz=HZ,
                   coverage=coverage(samples[:-1], method in VIA_RELAY, channel.midpoint_dbm),
                   camera=dict(position_in_camera_link_m=LENS_M, near_m=NEAR_M),
                   wheel_torque_nm=WHEEL_TORQUE_NM,
                   mujoco=mj.__version__, radio=dict(**vars(channel), sigma=args.sigma, loss=args.loss),
                   source="playground" if args.from_playground else "inspection02")
    if layout:
        summary.update(source="generated", environment=layout.geometry())
        if planar:
            summary["fixed_xy"] = layout.fixed_xy
            summary["camera"]["settled"] = True
    if peers:
        summary["peer_protocol"] = peers.summary()
    (folder/"summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(method, outcome, t, {k: [e['capture'], e.get('confirmed')] for k,e in events.items()},
          "distance", distance, flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=(*METHODS, "all"), default="all")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--wall-db", type=float, default=38)
    parser.add_argument("--sigma", type=float, default=2)
    parser.add_argument("--loss", type=float, default=0.02)
    parser.add_argument("--depart", action="store_true",
                        help="Return after every capture for every strategy. Omit redundant direct run.")
    parser.add_argument("--from-playground", action="store_true", help="Build geometry locally on scene.zip")
    args = parser.parse_args()
    if not (0 <= args.wall_db <= 150 and 0 <= args.sigma <= 100 and 0 <= args.loss <= 1):
        parser.error("Expected wall-db 0–150, sigma 0–100 dB and loss 0–1")
    source = offline_scene(ROOT/".dist"/"scene.zip") if args.from_playground else ARCHIVE
    model, prefixes = load_scene(source)
    channel = Channel(tuple(WALLS.values()), wall_db=args.wall_db)
    fixed_x = calibrate(channel)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = ROOT / ".dist" / "inspection02" / f"{args.seed}-{stamp}"
    folder.mkdir(parents=True, exist_ok=False)
    print("Results:", folder.relative_to(ROOT), "Fixed X:", fixed_x, flush=True)
    methods = METHODS if args.method == "all" else (args.method,)
    if args.depart:
        methods = tuple(m for m in methods if m != "direct") or ("return",)
    with mj.Renderer(model, height=480, width=640) as renderer:
        for method in methods:
            run(model, prefixes, renderer, method, args, channel, fixed_x, folder/method)
    build_replay(folder)


if __name__ == "__main__":
    main()
