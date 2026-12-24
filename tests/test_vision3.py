import unittest

import numpy as np

from relay_on_me import ROOT
from relay_on_me.diagnostics.state3_trials import scripted
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.state3 import SUPPORT
from relay_on_me.inspection02.vision import RGB_SHAPE, VisionDecision
from relay_on_me.inspection02.warehouse import ARCHIVE
from tests.test_state3 import warehouse


@unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
class Vision3Test(unittest.TestCase):
    def test_local_actors_privileged_critic(self):
        with MultiAgentEnv(warehouse(), "vision", state_version=3) as env:
            obs, _ = env.reset()
            state = env.state()
            self.assertEqual(state.shape, (135,))
            for role, size, actions, start, extra in (("Scout", 50, 4, 0, 7), ("Relay", 70, 8, 54, 12)):
                view = obs[role]
                self.assertIsInstance(view, VisionDecision)
                self.assertEqual(view.rgb.shape, RGB_SHAPE)
                self.assertEqual(view.observation.shape, (size,))
                self.assertEqual(view.mask.shape, (actions,))
                end = start + size
                np.testing.assert_array_equal(state[end-extra:end], view.observation[-extra:])
                np.testing.assert_array_equal(state[end:end+actions], view.mask)
            self.assertTrue(obs["Relay"].mask[SUPPORT])
            self.assertEqual(obs["Relay"].targets[SUPPORT], env.v3.plan.stage)
            # Change only privileged pose metadata while holding images and telemetry fixed.
            x, y, yaw = env.poses["Relay"]
            env.poses["Relay"] = (x+.5, y, yaw)
            again = env._observe()
            for role in obs:
                np.testing.assert_array_equal(obs[role].observation, again[role].observation)
                np.testing.assert_array_equal(obs[role].mask, again[role].mask)
            self.assertFalse(np.array_equal(state, env.state()))

    def test_support_ablated(self):
        with MultiAgentEnv(warehouse(), "vision", state_version=3, ablation="no-support") as env:
            obs, _ = env.reset()
            self.assertFalse(obs["Relay"].mask[SUPPORT])
            self.assertIsNone(env.v3.plan)

    def test_scripted_handoff(self):
        with MultiAgentEnv(warehouse(), "vision", state_version=3) as env:
            obs, _ = env.reset()
            while env.active:
                obs, _, _, _, info = env.step(scripted(obs, wait=True))
            row = info["coordination"]
            self.assertIsNotNone(row["arrived_s"], row)
            self.assertLess(row["accepted_s"], row["arrived_s"])
            self.assertEqual(info["outcome"], "success")
