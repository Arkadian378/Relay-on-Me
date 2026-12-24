import unittest

from relay_on_me.learning.ablation_sweep import VARIANTS
from relay_on_me.learning.wall_report import by_loss, identities, matrix, wall_delta
from relay_on_me.learning.wall_sweep import paired_cases
from tests.test_evaluation_report import episode
from tests.test_wall_sweep import block


class WallReportTest(unittest.TestCase):
    def setUp(self):
        self.src = {f"{arm}-7-selected": dict(variant=arm, roles=["selected"], update=400,
                                             state_version=3, init_seed=7) for arm in VARIANTS}
        self.cases = paired_cases(block())
        self.rows = []
        for label in self.src:
            for i, spec in enumerate(self.cases):
                acks = 2 if i == 20 and label.startswith("no-") else 3
                self.rows.append(dict(episode(spec, label, i, acks), steps=1, masks=[[2, 1]],
                                      coordination=dict(crossing=False, ready_s=None, granted_s=None,
                                                        accepted_s=None, arrived_s=None, support_steps=0)))

    def test_matched_effect_directions_and_repeat(self):
        cells = matrix(self.cases, self.src, reversed(self.rows))
        result, rows = by_loss(cells, *identities(self.src))
        self.assertEqual(len(rows), 60)
        self.assertEqual(rows[0]["low_min_C_capture_margin_s"], 179)
        self.assertEqual(rows[0]["high_min_C_confirmed_margin_s"], 176)
        self.assertIsNone(rows[20]["high_min_C_confirmed_margin_s"])
        self.assertEqual(result["variants"]["no-crossing"]["effect"]["lost"], [0])
        self.assertEqual(result["comparisons"][1]["gained"], [0])
        group = cells["full-7-selected"]
        self.assertEqual(group[20]["repeat"], 1)
        with self.assertRaises(ValueError):
            wall_delta(group[:20], reversed(group[20:]))

    def test_reject_incomplete_or_corrupt_pairs(self):
        with self.assertRaises(ValueError):
            matrix(self.cases, self.src, self.rows[:-1])
        self.cases[20]["radio"]["seed"] += 1
        with self.assertRaises(ValueError):
            matrix(self.cases, self.src, self.rows)
