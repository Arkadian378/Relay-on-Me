import unittest
from unittest.mock import Mock

import numpy as np

from relay_on_me.inspection02.policy import Decision
from relay_on_me.inspection02.state3 import RELAY_V3, SUPPORT
from relay_on_me.learning.cooperation_policies import Trace, bits, restrict


def decision(*actions):
    mask = np.array([i in actions for i in range(len(RELAY_V3))])
    mask.setflags(write=False)
    return Decision(np.zeros(70), RELAY_V3, mask, ())


class TraceTest(unittest.TestCase):
    def test_only_discretionary_support_is_masked(self):
        for action in (0, SUPPORT):
            view = decision(action)
            self.assertIs(restrict(view), view)
        view = decision(1, 3, SUPPORT)
        changed = restrict(view)
        self.assertIs(view.observation, changed.observation)
        self.assertEqual(bits(changed.mask), 10)
        self.assertEqual(bits(view.mask), 10 + (1 << SUPPORT))

    def test_original_mask_survives_restriction_and_slot_completion(self):
        model = Mock()
        obs = {1: dict(Scout=decision(0, 1), Relay=decision(0, SUPPORT))}
        trace = Trace(model, "-restricted", 2)
        with self.assertRaises(ValueError):
            trace.train(True)
        trace.act(obs, deterministic=True)
        self.assertEqual(trace.masks, [[], [[3, 1 + (1 << SUPPORT)]]])
        passed = model.act.call_args.args[0][1]
        self.assertIs(passed["Scout"], obs[1]["Scout"])
        self.assertEqual(bits(passed["Relay"].mask), 1)
        for arm in ("", "-parked"):
            Trace(model, arm, 2).act(obs, deterministic=True)
            self.assertIs(model.act.call_args.args[0], obs)
