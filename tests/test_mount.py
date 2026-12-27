import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from relay_on_me.inspection02 import mount
from relay_on_me.inspection02.warehouse import ARCHIVE


class MountTest(unittest.TestCase):
    def setUp(self):
        self.pair = {r: SimpleNamespace(uuid=r, environment_uuid="env") for r in mount.ROLES}
        self.cw = Mock()
        self.scene = SimpleNamespace(name=mount.SCENE, has_running_simulation=False)
        self.cw.environments.get.return_value = self.scene
        self.positions = dict.fromkeys(mount.ROLES, mount.STOCK)

        def sensors(role):
            return [dict(name="front_camera", parent_link="camera_link", type="camera",
                         parameters=dict(fovy=124.5), pose=dict(
                             position=dict(zip("xyz", self.positions[role])),
                             orientation=dict(zip("wxyz", mount.ROTATION))))]

        def update(role, name, change):
            self.assertEqual(name, "front_camera")
            self.assertEqual(set(change), {"pose"})
            self.assertEqual(set(change["pose"]), {"position"})
            self.positions[role] = tuple(change["pose"]["position"][k] for k in "xyz")

        self.cw.twins.list_sensors.side_effect = sensors
        self.cw.twins.update_sensor.side_effect = update
        self.cw.environments.export_mujoco_scene.side_effect = lambda _: self.positions.copy()

    @patch.object(mount, "exported_mounts", side_effect=lambda data, layout: data)
    def test_check_apply_retry_restore(self, export):
        mount.configure(self.cw, self.pair)
        self.cw.twins.update_sensor.assert_not_called()
        for _ in range(2):
            mount.configure(self.cw, self.pair, mount.LENS_M)
        self.assertEqual(self.cw.twins.update_sensor.call_count, 2)
        self.assertEqual(set(self.positions.values()), {mount.LENS_M})
        mount.configure(self.cw, self.pair, mount.STOCK)
        self.assertEqual(set(self.positions.values()), {mount.STOCK})
        self.cw.environments.simulations.start.assert_not_called()

    @patch.object(mount, "exported_mounts", side_effect=lambda data, layout: data)
    def test_no_changes_when_busy_or_unknown(self, export):
        self.scene.has_running_simulation = True
        with self.assertRaises(RuntimeError):
            mount.configure(self.cw, self.pair, mount.LENS_M)
        self.scene.has_running_simulation = False
        self.positions["Relay"] = (.123, 0., .05)
        with self.assertRaises(ValueError):
            mount.configure(self.cw, self.pair, mount.LENS_M)
        self.cw.twins.update_sensor.assert_not_called()

    @unittest.skipUnless(ARCHIVE.is_file(), "Local export required")
    def test_recognize_export(self):
        self.assertEqual(set(mount.exported_mounts(ARCHIVE.read_bytes())), set(mount.ROLES))
