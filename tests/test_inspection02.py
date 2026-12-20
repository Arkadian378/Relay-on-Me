import hashlib
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import mujoco as mj

from relay_on_me import ROOT
from relay_on_me.inspection02.mission import (
    LANE_Y, MAX_X, Probe, Radio, calibrate, command, coverage, run,
)
from relay_on_me.inspection02.replay import build_replay
from relay_on_me.inspection02.warehouse import (
    ARCHIVE, BASE, PANELS, WALLS, boxes, objects, offline_scene,
)
from relay_on_me.local_motion import HZ, load_scene
from relay_on_me.radio import Channel

CHANNEL = Channel(tuple(WALLS.values()))


class Inspection02Test(unittest.TestCase):
    def test_geometry_and_calibration(self):
        self.assertEqual(len(set(n for n, *_ in boxes())), 25)
        self.assertEqual(len(list(objects())), 25)
        point = (calibrate(CHANNEL), LANE_Y)
        self.assertEqual(CHANNEL.link(point, BASE)["walls"], 0)
        self.assertEqual(CHANNEL.link(point, PANELS["C"])["walls"], 0)
        self.assertTrue(any(CHANNEL.link(point, p)["walls"] for p in PANELS.values()))
        self.assertNotEqual(calibrate(Channel(CHANNEL.walls, wall_db=12)), point[0])

    def test_channel_paired_and_loss(self):
        a, b = [Radio(CHANNEL, 7, 2, 0.02) for _ in range(2)]
        args = PANELS["B"], (0, LANE_Y)
        sequence = [a.sample(*args) for _ in range(8)]
        self.assertEqual(sequence, [b.sample(*args) for _ in range(8)])
        self.assertNotEqual(sequence[0], sequence[1])
        self.assertTrue(all(v["p"] == 0 for v in Radio(CHANNEL, 7, 0, 1).sample(*args).values()))

    def test_probe_uses_beacons_and_stops(self):
        controller = Probe()
        for _ in range(4):
            self.assertEqual(controller.command(False, True, 0), 0)
        self.assertGreater(controller.command(False, True, 0), 0)
        self.assertEqual(controller.command(False, False, 0), 0)
        self.assertEqual(controller.command(False, True, MAX_X), 0)
        for _ in range(3):
            self.assertGreater(controller.command(True, True, 1), 0)
        self.assertEqual(controller.command(True, True, 1), 0)

    def test_waypoint_transitions(self):
        a = PANELS["A"]
        self.assertEqual(command("south", (a[0], -0.75, -math.pi/2), a)[0], "approach")
        self.assertEqual(command("approach", (*a, -math.pi/2), a)[0], "hold")
        self.assertLess(command("reverse", (*a, -math.pi/2), a)[1], 0)
        self.assertEqual(command("reverse", (a[0], -0.75, -math.pi/2), a)[0], "east")

    def test_outage_either_hop(self):
        samples = [{"sr": {"dbm": a}, "rb": {"dbm": b}, "sb": {"dbm": -50}}
                   for a, b in [(-90, -50), (-50, -90), (-50, -50), (-90, -90)]]
        report = coverage(samples, True, -72)
        self.assertEqual(report["longest_below_threshold_s"], 2/HZ)
        self.assertEqual(report["above_threshold_fraction"], .25)
        self.assertEqual(coverage(samples, False, -72)["below_threshold_s"], 0)

    @unittest.skipUnless(ARCHIVE.exists() or (ROOT/".dist"/"scene.zip").exists(), "No local scene")
    def test_three_distinct_confirmed_images_and_replay(self):
        args = SimpleNamespace(seed=7, sigma=2, loss=.02, from_playground=not ARCHIVE.exists(),
                               depart=False)
        source = offline_scene(ROOT/".dist"/"scene.zip") if args.from_playground else ARCHIVE
        model, prefixes = load_scene(source)
        model.vis.headlight.ambient[:] = .55
        model.vis.headlight.diffuse[:] = .68
        with tempfile.TemporaryDirectory() as tmp, mj.Renderer(model, height=480, width=640) as renderer:
            folder = Path(tmp)/"reactive"
            result = run(model, prefixes, renderer, "reactive", args, CHANNEL, calibrate(CHANNEL), folder)
            self.assertEqual(result["outcome"], "success")
            self.assertEqual(result["wheel_torque_nm"], .16)
            for role in ("Scout", "Relay"):
                for i in range(4):
                    self.assertEqual(tuple(model.actuator(f"{role}_drive_{i}").forcerange), (-.16, .16))
            self.assertLessEqual(result["elapsed_s"], 180)
            received = set()
            for name in PANELS:
                event = result["events"][name]
                self.assertLess(event["capture"], event["received"])
                self.assertLess(event["received"], event["confirmed"])
                image = (folder/f"base_{name}.jpg").read_bytes()
                self.assertEqual(image, (folder/f"scout_{name}.jpg").read_bytes())
                received.add(hashlib.sha256(image).hexdigest())
            self.assertEqual(len(received), 3)
            self.assertFalse(result["depart_immediately"])
            args.depart = True
            fast = run(model, prefixes, renderer, "fixed", args, CHANNEL, calibrate(CHANNEL),
                       folder.parent/"fixed")
            self.assertTrue(fast["depart_immediately"])
            self.assertLess(fast["events"]["B"]["capture"], result["events"]["B"]["capture"])
            build_replay(folder.parent)
            self.assertNotIn("/*DATA*/null", (folder.parent/"inspection02.html").read_text(encoding="utf-8"))
