import importlib.util
import unittest

import numpy as np

from relay_on_me import ROOT
from relay_on_me.diagnostics.state3_trials import scripted
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.rewards import MissionRewards
from relay_on_me.inspection02.scout_rules import ADVANCE, CAPTURE, HOLD, RETURN, ScoutRules
from relay_on_me.inspection02.state3 import check_version
from relay_on_me.inspection02.warehouse import ARCHIVE
from tests.test_scout_rules import decision
from tests.test_state3 import warehouse


class Vision4Test(unittest.TestCase):
    def test_explicit_version_and_unchanged_rewards(self):
        check_version("vision", 4, None)
        with self.assertRaises(ValueError):
            check_version("state", 4, None)
        for arm in (None, "no-speed", "no-bonus"):
            self.assertEqual(vars(MissionRewards(state_version=4, ablation=arm)),
                             vars(MissionRewards(state_version=3, ablation=arm)))

    def test_progress_only_without_pending_ack(self):
        for action in (ADVANCE, CAPTURE):
            for enabled, guards in ((True, True), (True, False), (False, True)):
                view = decision(HOLD, action)
                ScoutRules(require_progress=enabled, guards=guards).restrict(view, False)
                self.assertEqual(bool(view.mask[HOLD]), not (enabled and guards))
                self.assertTrue(view.mask[action])
        rules = ScoutRules(require_progress=True)
        stopped = decision(HOLD)
        rules.restrict(stopped, False)
        self.assertTrue(stopped.mask[HOLD])
        rules.record(CAPTURE, decision(CAPTURE).mask, False)
        waiting = decision(HOLD, ADVANCE, RETURN)
        rules.restrict(waiting, True)
        self.assertTrue(waiting.mask[HOLD])
        rules.record(HOLD, waiting.mask, True)
        waiting = decision(HOLD, ADVANCE, RETURN)
        rules.restrict(waiting, True)
        np.testing.assert_array_equal(waiting.mask, [True, False, False, False])
        cleared = decision(HOLD, ADVANCE)
        rules.restrict(cleared, False)
        self.assertFalse(cleared.mask[HOLD])

    @unittest.skipUnless(importlib.util.find_spec("torch"), "Requires PyTorch")
    def test_forced_progress_has_zero_log_probability_and_no_gradient(self):
        import torch
        from relay_on_me.learning.networks import MAPPO

        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        model = MAPPO("vision", state_version=4)
        self.assertEqual(model.central_size, 135)
        self.assertEqual(len(model.actors["Relay"].actions), 8)
        actor = model.actors["Scout"]
        mask = torch.tensor([[False, True, False, False], [True, True, False, True]])
        x = torch.randn(2, 50, requires_grad=True)
        dist = actor(x, mask, torch.rand(2, 3, 84, 84))
        logs = dist.log_prob(torch.tensor([ADVANCE, HOLD]))
        self.assertEqual(logs[0].item(), 0.)
        self.assertTrue(torch.isfinite(logs).all())
        logs.sum().backward()
        self.assertEqual(x.grad[0].abs().sum().item(), 0.)
        self.assertGreater(x.grad[1].abs().sum().item(), 0.)

    @unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
    def test_mask_is_shared_by_actor_and_critic_through_handoff(self):
        with MultiAgentEnv(warehouse(), "vision", state_version=4) as env:
            obs, _ = env.reset()
            np.testing.assert_array_equal(obs["Scout"].mask, [False, True, False, False])
            with self.assertRaises(ValueError):
                env.step(dict(Scout=HOLD, Relay=HOLD))
            choices = 0
            while env.active:
                view = obs["Scout"]
                np.testing.assert_array_equal(view.mask, env.state()[50:54])
                if len(env.photos) == len(env.score.acks) and (view.mask[ADVANCE] or view.mask[CAPTURE]):
                    self.assertFalse(view.mask[HOLD])
                choices += int(view.mask.sum() > 1)
                obs, _, _, _, info = env.step(scripted(obs, wait=True))
            self.assertGreater(choices, 0)
            self.assertEqual(info["outcome"], "success")
            self.assertIsNotNone(info["coordination"]["arrived_s"])
            obs, _ = env.reset()
            self.assertFalse(obs["Scout"].mask[HOLD])
