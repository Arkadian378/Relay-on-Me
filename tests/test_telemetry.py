import math
import unittest

from relay_on_me.inspection02.telemetry import PoseGuard, ROLES


class PoseTest(unittest.TestCase):
    def setUp(self):
        self.guard = PoseGuard()
        self.pos = dict(x=1, y=2, z=0, source_type="sim", timestamp=1)
        self.rot = dict(rotation=dict(w=.707, x=0, y=0, z=-.707),
                        source_type="sim", timestamp_ms=1000)
        for r in ROLES:
            self.guard.receive(r, "position", self.pos, False, 2)
            self.guard.receive(r, "rotation", self.rot, False, 2)

    def test_signed_yaw_and_expiry(self):
        poses, until = self.guard.read(2.1)
        self.assertAlmostEqual(poses["Scout"][2], -math.pi/2)
        self.assertEqual(poses["Relay"][:2], (1, 2))
        self.assertIsNone(self.guard.read(1.9))
        self.assertIsNone(self.guard.read(until))
        self.assertIsNone(PoseGuard().read(2))

    def test_no_refresh_for_bad_messages(self):
        for patch in [dict(source_type="real"), dict(rotation={}),
                      dict(rotation=dict(w=0, x=1, y=0, z=0)),
                      dict(rotation=dict(w=0, x=0, y=0, z=0)),
                      dict(timestamp_ms=math.nan), dict(timestamp_ms=1000)]:
            data = dict(self.rot, timestamp_ms=1100) | patch
            self.assertFalse(self.guard.receive("Scout", "rotation", data, False, 2.2))
        self.assertFalse(self.guard.receive("Relay", "position", self.pos | {"timestamp":2},
                                            True, 2.2))
        self.assertEqual(self.guard.read(2.2)[1], 2.3)

    def test_lagging_rotation_blocks_pair(self):
        for role in ROLES:
            self.guard.receive(role, "position", self.pos | {"timestamp":1.2}, False, 2.2)
        self.guard.receive("Relay", "rotation", self.rot | {"timestamp_ms":1200}, False, 2.2)
        self.assertIsNone(self.guard.read(2.2))
