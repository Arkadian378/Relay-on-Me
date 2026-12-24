import math
import unittest
from types import SimpleNamespace

import numpy as np

from relay_on_me import ROOT
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.learning.vision_sweep import telemetry
from tests.test_state3 import warehouse


class TelemetryTest(unittest.TestCase):
    def test_selects_current_panel_and_handles_completed_scout(self):
        state = np.zeros(135)
        views = dict(Scout=SimpleNamespace(observation=np.zeros(50)),
                     Relay=SimpleNamespace(observation=np.zeros(70)))
        for i in range(3):
            state[28+2*i] = (i+1)/16
            views["Scout"].observation[34:34+i] = 1
            self.assertEqual(telemetry(views, state)["target_m"], i+1)
        views["Scout"].observation[36] = 1
        self.assertIsNone(telemetry(views, state)["target_m"])
        with self.assertRaises(ValueError):
            telemetry(views, state[:115])

    @unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
    def test_matches_physics_and_odometry_without_changing_decisions(self):
        with MultiAgentEnv(warehouse(), "vision", state_version=3) as env:
            obs, _ = env.reset()
            obs, *_ = env.step(dict(Scout=1, Relay=7))
            before = {k: v.observation.copy() for k, v in obs.items()}
            sample = telemetry(obs, env.state())
            for role in obs:
                np.testing.assert_array_equal(before[role], obs[role].observation)
                xy = env.poses[role][:2]
                estimate = env.sensors[role].odometry.estimate[:2]
                self.assertAlmostEqual(sample[role.lower()+"_error_m"], math.dist(xy, estimate), places=5)
                if role == "Scout":
                    goal = env.layout.panels["A"]
                    self.assertAlmostEqual(sample["target_m"], math.dist(xy, goal), places=5)
                    self.assertAlmostEqual(sample["estimate_m"], math.dist(estimate, goal), places=5)
