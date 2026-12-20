import math
import unittest

from relay_on_me import ROOT
from relay_on_me.inspection02.control import LocalControl
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import HZ, ROLES


@unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist" / "scene.zip").exists(), "No local scene")
class LocalControlTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.control = LocalControl()
        cls.addClassCleanup(cls.control.close)

    def setUp(self):
        self.initial = self.control.reset()

    def test_peer_clock_pauses_and_reset_clears_queue(self):
        self.assertEqual(self.initial["peers"]["Relay"]["status"], "missing")
        for _ in range(20):
            sample = self.control.step("Scout", "stop")
        self.assertTrue(sample["peers"]["Relay"]["valid"])
        self.assertEqual(sample["peers"], self.control.state()["peers"])
        self.assertEqual(self.control.reset()["peers"], self.initial["peers"])

    def test_selective_motion_brake_and_reset(self):
        for role, parked in (ROLES, ROLES[::-1]):
            with self.subTest(role=role):
                self.assertEqual(self.control.reset(), self.initial)
                for _ in range(HZ):
                    moving = self.control.step(role, "forward")
                    self.assertFalse(self.control.data.ctrl.any())
                self.assertEqual(moving["t"], 1)
                self.assertAlmostEqual(moving[role.lower() + "_v"], .30, delta=.01)
                stopped = self.control.step(role, "stop")
                self.assertAlmostEqual(stopped[role.lower()][0], .30, delta=.01)
                self.assertLess(stopped["distance_m"][parked], .001)
                self.assertLess(abs(stopped[role.lower() + "_v"]), .01)
                self.assertEqual(self.control.state(), stopped)

    def test_turn_and_camera(self):
        for role, action, sign in (("Scout", "left", 1), ("Relay", "right", -1)):
            before = self.control.frame(role)
            for _ in range(HZ):
                moved = self.control.step(role, action)
            self.assertGreater(sign * moved[role.lower()][2], .05)
            self.assertNotEqual(before, self.control.frame(role))
            self.control.reset()

    def test_quarter_turn_and_braking(self):
        for role, parked in (ROLES, ROLES[::-1]):
            for action, sign in (("left", 1), ("right", -1)):
                with self.subTest(role=role, action=action):
                    self.assertEqual(self.control.reset()["wheel_torque_nm"], .16)
                    for _ in range(5 * HZ):
                        moving = self.control.step(role, action)
                        angle = sign * math.degrees(moving[role.lower()][2])
                        if angle >= 90:
                            break
                    self.assertGreaterEqual(angle, 90)
                    stopped = self.control.step(role, "stop")
                    settled = self.control.step(role, "stop")
                    self.assertFalse(settled["collision"])
                    self.assertLess(settled["distance_m"][parked], .001)
                    self.assertLess(settled["distance_m"][role], .04)
                    final = sign * math.degrees(settled[role.lower()][2])
                    self.assertLess(abs(final - angle), 1)
                    self.assertLess(abs(final - sign * math.degrees(stopped[role.lower()][2])), .05)

    def test_missing_or_invalid_pose_timestamp_brakes_both_rovers(self):
        for offset in (-1 / HZ, 1 / HZ, math.nan):
            self.control.reset()
            self.control.step("Scout", "forward")
            self.control.sample_time += offset
            blocked = self.control.step("Relay", "forward")
            self.assertEqual(blocked["state"], "stale")
            self.assertLess(abs(blocked["scout_v"]), .01)
            self.assertLess(blocked["distance_m"]["Relay"], .001)
            self.assertEqual(self.control.step("Relay", "forward")["state"], "forward")

    def test_collision_freezes_until_reset(self):
        for _ in range(6 * HZ):
            result = self.control.step("Scout", "backward")
            if result["collision"]:
                break
        self.assertTrue(result["collision"])
        self.assertFalse(self.control.data.ctrl.any())
        self.assertEqual(self.control.step("Relay", "forward"), result)
        self.assertEqual(self.control.reset(), self.initial)

    def test_invalid_command_does_not_advance(self):
        for args in (("Scout", "jump"), ("unknown", "forward")):
            with self.assertRaises(ValueError):
                self.control.step(*args)
            self.assertEqual(self.control.state(), self.initial)
