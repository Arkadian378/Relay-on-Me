import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from relay_on_me.inspection02 import cloud


class CloudTest(unittest.TestCase):
    def setUp(self):
        self.cw = Mock()
        self.cw.config.runtime_mode = "simulation"
        self.cw.workspaces.list.return_value = [Mock()]
        self.manager = self.cw.environments.simulations
        self.manager.get_active.return_value = None
        self.manager.preflight.return_value = dict(enabled=True, eligible=True)
        self.sim = self.manager.start.return_value
        self.sim.is_terminal = False
        self.sim.backend = "mujoco"
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)/"pilot"
        pair = {r: Mock(environment_uuid="scene") for r in cloud.ROLES}
        for key in ["prepare", "exported_mounts", "FeedbackMission", "subscribe", "control"]:
            p = patch.object(cloud, key)
            self.addCleanup(p.stop)
            setattr(self, key, p.start())
        self.prepare.return_value = pair
        self.exported_mounts.return_value = {r: [.054, 0., .002] for r in cloud.ROLES}
        self.FeedbackMission.return_value.__enter__.return_value = object()

    def test_existing_simulation_left_alone(self):
        self.manager.get_active.return_value = Mock()
        with self.assertRaises(RuntimeError):
            cloud.run(self.cw, None, self.folder)
        self.manager.start.assert_not_called()
        self.sim.stop.assert_not_called()

    def test_never_live(self):
        self.cw.config.runtime_mode = "live"
        with self.assertRaises(RuntimeError):
            cloud.run(self.cw, None, self.folder)
        self.manager.start.assert_not_called()

    def test_unknown_mount_fails_before_start(self):
        self.exported_mounts.side_effect = ValueError
        with self.assertRaises(ValueError):
            cloud.run(self.cw, None, self.folder)
        self.manager.start.assert_not_called()

    def test_cancel_before_billing(self):
        cancel = Mock()
        cancel.is_set.return_value = True
        with self.assertRaises(RuntimeError):
            cloud.run(self.cw, None, self.folder, cancel=cancel)
        self.manager.start.assert_not_called()

    def test_single_start_and_cleanup_on_failure(self):
        self.control.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            cloud.run(self.cw, None, self.folder)
        self.manager.start.assert_called_once_with("scene", backend="mujoco", duration=300,
                                                   stream_data=True)
        self.sim.stop.assert_called_once()
        self.assertEqual(self.cw.twin.return_value.locomotion.stop.call_count, 2)
        report = json.loads((self.folder/"report.json").read_bytes())
        self.assertTrue(report["stopped"])
        self.assertEqual(report["camera_link_xyz_m"], self.exported_mounts.return_value)
        self.assertEqual(report["outcome"], "interrupted")

    @patch.object(cloud.time, "sleep")
    @patch.object(cloud, "wait_pair")
    def test_cloud_camera_rejects_repeated_frame(self, wait, sleep):
        self.folder.mkdir()
        env, motors = Mock(), Mock()
        wait.return_value = ({"Scout": (1., 2., 0.)}, 3)
        env.layout.panels = {"B": (1., 2.)}
        buf = io.BytesIO()
        im = Image.new("RGB", (20, 20))
        im.putpixel((1, 1), (255, 255, 255))
        im.save(buf, "JPEG")
        motors.robots = {"Scout": Mock()}
        motors.robots["Scout"].get_frame.return_value = buf.getvalue()
        env.photos = {"A": buf.getvalue()}
        with self.assertRaises(RuntimeError):
            cloud.camera(env, motors, None, self.folder)
        motors.stop.assert_called_once()
        self.assertFalse((self.folder/"scout_B.jpg").exists())
