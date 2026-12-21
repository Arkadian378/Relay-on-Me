import unittest
from types import SimpleNamespace

import numpy as np

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.scout_rules import ADVANCE, CAPTURE, HOLD, IDLE_COST, MAX_IDLE, ScoutRules
from relay_on_me.inspection02.warehouse import ARCHIVE


def decision(*legal):
    return SimpleNamespace(mask=np.array([i in legal for i in range(4)]))


class ScoutRulesTest(unittest.TestCase):
    def test_idle_only_when_free_to_progress(self):
        for goal in (ADVANCE, CAPTURE):
            rules = ScoutRules()
            view = decision(HOLD, goal)
            for _ in range(MAX_IDLE):
                self.assertEqual(rules.record(HOLD, view.mask, False), IDLE_COST)
            rules.restrict(view, False)
            self.assertFalse(view.mask[HOLD])
            self.assertTrue(view.mask[goal])
            self.assertEqual(rules.record(goal, view.mask, False), 0)
            self.assertEqual(rules.idle, 0)
        self.assertEqual(rules.record(HOLD, decision(HOLD).mask, False), 0)
        self.assertEqual(rules.record(HOLD, decision(HOLD, ADVANCE).mask, True), 0)


@unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
class RulesEnvironmentTest(unittest.TestCase):
    def test_v2_masks_and_individual_cost_reset(self):
        layout = generate("warehouse", 7, shape="u", version=2)
        with MultiAgentEnv(layout, state_version=2) as env:
            obs, _ = env.reset()
            for _ in range(MAX_IDLE):
                self.assertTrue(obs["Scout"].mask[HOLD])
                obs, rewards, _, _, info = env.step(dict(Scout=HOLD, Relay=HOLD))
                self.assertAlmostEqual(rewards["Scout"] - info["team_reward"], -IDLE_COST, places=5)
                self.assertAlmostEqual(rewards["Relay"], info["team_reward"], places=5)
            self.assertFalse(obs["Scout"].mask[HOLD])
            self.assertFalse(env.state()[43])
            with self.assertRaises(ValueError):
                env.step(dict(Scout=HOLD, Relay=HOLD))
            self.assertTrue(env.reset()[0]["Scout"].mask[HOLD])
