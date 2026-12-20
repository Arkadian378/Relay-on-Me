import math
import unittest
from unittest.mock import Mock

import numpy as np

from relay_on_me.inspection02.control import LocalControl
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.peer import Inbox, LocalState
from relay_on_me.inspection02.policy import scout_decision, relay_decision
from relay_on_me.inspection02.vision import Odometry, VisionSensors, front_rgb
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import ROLES


class VisionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = generate("warehouse", 7, version=2, shape="u")

    def test_dead_reckoning_uses_relative_motion_and_independent_random_streams(self):
        def sample(role, seed):
            odom = Odometry(role, (1, 2, 0), (12, 9, math.pi), seed)
            self.assertEqual(odom.update((12, 9, math.pi)), (1, 2, 0))
            return odom.update((11, 9, -math.pi + .1))

        measured = sample("Scout", 7)
        np.testing.assert_allclose(measured, (2, 2, .1), atol=.05)
        self.assertEqual(sample("Scout", 7), measured)
        self.assertNotEqual(sample("Relay", 7), measured)
        self.assertNotEqual(sample("Scout", 8), measured)

    def test_local_frame_and_shared_action_contract(self):
        renderer = Mock()
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[:, :, 1] = 255
        renderer.render.return_value = frame
        for role, encode in zip(ROLES, (scout_decision, relay_decision)):
            sensor = VisionSensors(self.layout, role, {role: role}, self.layout.spawns[role], 7)
            own = sensor.local_state("hold")
            inbox = Inbox("Relay" if role == "Scout" else "Scout").read(0)
            obs = sensor.decision(renderer, None, 0, own, inbox)
            renderer.update_scene.assert_called_with(None, camera=role + "front_camera")
            state = encode(self.layout, 0, own, inbox, *([(), ()] if role == "Scout" else []))
            np.testing.assert_array_equal(obs.observation, state.observation)
            np.testing.assert_array_equal(obs.mask, state.mask)
            self.assertEqual(obs.targets, state.targets)
            self.assertEqual(obs.rgb.shape, (3, 84, 84))
            self.assertEqual(obs.rgb.dtype, np.float32)
            self.assertTrue(obs.rgb.flags.c_contiguous)
            np.testing.assert_array_equal(obs.rgb[:, 40, 40], [0, 1, 0])
            self.assertFalse(obs.rgb[:, 0].any())
            with self.assertRaises(ValueError):
                sensor.decision(renderer, None, 0, LocalState((0, 0, 0), "hold"), inbox)
        with self.assertRaises(ValueError):
            sensor.decision(renderer, None, 0, own, inbox, captured=("A",))
        renderer.render.return_value = frame[:, :, 0]
        with self.assertRaises(ValueError):
            front_rgb(renderer, None, "Scout")

    @unittest.skipUnless(ARCHIVE.exists(), "Local Inspection 02 export required")
    def test_mujoco_front_cameras_are_distinct(self):
        control = LocalControl(self.layout)
        self.addCleanup(control.close)
        control.frame("Scout")
        a, b = [front_rgb(control.renderer, control.data, control.prefixes[r]) for r in ROLES]
        self.assertGreater(float(a.std()), .01)
        self.assertGreater(float(b.std()), .01)
        self.assertFalse(np.array_equal(a, b))
