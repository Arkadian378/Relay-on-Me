import unittest
from copy import deepcopy
from types import SimpleNamespace

import numpy as np

from relay_on_me.learning.vision_idle import check_prefix, progress, summarize
from relay_on_me.learning.vision_sweep import SEEDS
from tests.test_vision_report import mission


class IdleInterventionTest(unittest.TestCase):
    def test_require_available_action_and_no_pending_confirmation(self):
        view = SimpleNamespace(observation=np.zeros(50), mask=[True, True, False, False])
        self.assertEqual(progress(view, 0), 1)
        view.observation[34] = 1
        self.assertEqual(progress(view, 0), 0)
        view.observation[37] = 1
        view.mask = [True, False, True, False]
        self.assertEqual(progress(view, 0), 2)
        self.assertEqual(progress(view, 2), 2)
        view.mask[2] = False
        self.assertEqual(progress(view, 0), 0)

    def test_divergence_and_unchanged_relay(self):
        row = dict(actions=[[1, 0], [0, 0]], masks=[[3, 1], [3, 3]], events={}, outcome="timeout")
        check_prefix(row, deepcopy(row), None)
        trial = deepcopy(row)
        trial["actions"][1] = [1, 1]
        with self.assertRaisesRegex(ValueError, "Wrong first"):
            check_prefix(row, trial, 1)
        trial["actions"][1] = [1, 0]
        check_prefix(row, trial, 1)
        trial["actions"][0] = [0, 0]
        with self.assertRaisesRegex(ValueError, "before intervention"):
            check_prefix(row, trial, 1)

    def test_matches_all_seeds_without_filtering_outcomes(self):
        spec = dict(seed=5, family="office", shape="u", radio=dict(seed=42, wall_db=12))
        base = [mission(spec, f"vision-{i}", 0) for i in SEEDS]
        trial = [mission(spec, f"vision-{i}", 3) for i in SEEDS]
        for r in trial:
            for t in (0, 4, 8):
                r["actions"][t][0] = 1
        summary, rows = summarize([spec], base, trial)
        self.assertEqual(len(rows), len(SEEDS))
        self.assertEqual(summary["overall"]["delta"]["success_pp"], 100)
        with self.assertRaises(ValueError):
            summarize([spec], base, trial[:-1])
