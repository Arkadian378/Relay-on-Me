import unittest
from types import SimpleNamespace

import numpy as np

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.scout_rules import (
    ADVANCE, CAPTURE, HOLD, IDLE_COST, MAX_IDLE, RETURN, REVERSAL_COST, ScoutRules,
)
from relay_on_me.inspection02.warehouse import ARCHIVE


def decision(*legal):
    return SimpleNamespace(mask=np.array([i in legal for i in range(4)]))


class ScoutRulesTest(unittest.TestCase):
    def test_retreat_is_available_again_only_after_new_capture(self):
        rules = ScoutRules()
        view = decision(HOLD, ADVANCE, RETURN)
        rules.restrict(view, True)
        self.assertTrue(view.mask[RETURN])
        self.assertEqual(rules.record(RETURN, view.mask, True), 0)
        rules.record(HOLD, view.mask, True)
        self.assertEqual(rules.record(ADVANCE, view.mask, True), REVERSAL_COST)
        rules.restrict(view, True)
        self.assertFalse(view.mask[RETURN])
        rules.record(HOLD, view.mask, True)
        next_view = decision(HOLD, CAPTURE, RETURN)
        rules.restrict(next_view, True)
        self.assertFalse(next_view.mask[RETURN])
        rules.record(CAPTURE, next_view.mask, True)
        last = decision(HOLD, RETURN)
        rules.restrict(last, True)
        self.assertTrue(last.mask[RETURN])

    def test_no_reversal_cost_when_return_is_no_longer_legal(self):
        rules = ScoutRules()
        rules.record(RETURN, decision(HOLD, RETURN).mask, True)
        self.assertEqual(rules.record(ADVANCE, decision(HOLD, ADVANCE).mask, False), 0)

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
