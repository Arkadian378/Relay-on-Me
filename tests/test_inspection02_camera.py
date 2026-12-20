import tempfile
import unittest
from pathlib import Path

from relay_on_me.inspection02.camera import diagnose
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import RADIUS


@unittest.skipUnless(ARCHIVE.exists(), "No local Inspection 02 archive")
class InspectionCameraTest(unittest.TestCase):
    def test_self_occlusion_height_and_motion(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = diagnose(Path(tmp))
        for role in ("Scout", "Relay"):
            with self.subTest(role=role):
                rover = report["rovers"][role]
                after = rover["after"]
                self.assertGreater(rover["before"]["self_pixels"], 0)
                self.assertEqual(after["self_pixels"], 0)
                self.assertGreater(after["forward"][0], 0.999)
                self.assertAlmostEqual(after["chassis_z_m"], RADIUS, delta=0.001)
                self.assertAlmostEqual(after["camera_xyz_m"][2], 0.23, delta=0.001)
                self.assertEqual(rover["moving"]["self_pixels"], 0)
                self.assertTrue(rover["moving"]["changed"])
                self.assertAlmostEqual(rover["moving"]["elapsed_s"], 0.5)
