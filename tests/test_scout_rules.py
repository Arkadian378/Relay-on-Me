import unittest
from types import SimpleNamespace

import numpy as np

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.rewards import MissionRewards
from relay_on_me.inspection02.scout_rules import (
    ACK_WINDOW_S, ADVANCE, CAPTURE, HOLD, IDLE_COST, MAX_IDLE, RETURN, REVERSAL_COST, ScoutRules,
)
from relay_on_me.inspection02.warehouse import ARCHIVE


def decision(*legal):
    return SimpleNamespace(mask=np.array([i in legal for i in range(4)]), observation=np.zeros(43))


class ScoutRulesTest(unittest.TestCase):
    def test_wait_is_optional_and_expires_at_shutter_plus_eight(self):
        rules = ScoutRules()
        rules.record(CAPTURE, decision(HOLD, CAPTURE).mask, False)
        for t in range(1, ACK_WINDOW_S):
            view = decision(HOLD, ADVANCE, RETURN)
            rules.restrict(view, True)
            self.assertEqual(view.observation[-1], -1.)
            self.assertTrue(view.mask[HOLD])
            self.assertEqual(view.mask[ADVANCE], t == 1)
            self.assertEqual(rules.record(HOLD, view.mask, True), 0)
        expired = decision(HOLD, ADVANCE, RETURN)
        rules.restrict(expired, True)
        self.assertFalse(expired.mask[HOLD])
        self.assertTrue(expired.mask[ADVANCE])
        stopped = decision(HOLD)
        rules.restrict(stopped, True)
        self.assertTrue(stopped.mask[HOLD])

    def test_early_ack_or_departure_releases_option(self):
        for action in (ADVANCE, HOLD):
            rules = ScoutRules()
            rules.record(CAPTURE, decision(HOLD, CAPTURE).mask, False)
            rules.record(action, decision(HOLD, ADVANCE, RETURN).mask, True)
            after = decision(HOLD, ADVANCE)
            rules.restrict(after, action == ADVANCE)
            self.assertTrue(after.mask[ADVANCE])
            self.assertEqual(after.observation[-1], 0.)

    def test_bonus_requires_a_new_on_site_ack(self):
        for onsite in (True, False):
            scores = [MissionRewards(state_version=v) for v in (1,2)]
            events = dict(A=dict(sha256="a", capture=1.))
            for t in (1,2,3):
                if t == 2:
                    events["A"].update(confirmed=2., ack_at_panel=onsite)
                a,b = [s.advance(t, events, dict(Scout=0., Relay=0.)) for s in scores]
                self.assertAlmostEqual(b.team-a.team, 10. if onsite and t == 2 else 0.)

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
