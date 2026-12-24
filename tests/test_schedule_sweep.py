import unittest

from relay_on_me.learning.schedule_sweep import ARMS, summarize
from tests.test_evaluation_report import episode


class ScheduleReplayTest(unittest.TestCase):
    def test_constant_reference_and_complete_audit(self):
        case = dict(seed=5, family="office", shape="u", radio=dict(seed=42, wall_db=12))
        rows = [dict(episode(case, arm, 0, 3 if arm == "lr" else 2), steps=1, masks=[[2, 1]],
                     coordination=dict(crossing=False, ready_s=None, granted_s=None,
                                       accepted_s=None, arrived_s=None, support_steps=0))
                for arm in ARMS]
        summary, _ = summarize([case], reversed(rows))
        self.assertTrue(all(pair["right"] == "constant" for pair in summary["pairs"]))
        self.assertEqual(summary["pairs"][1]["gained"], [5])
        with self.assertRaises(ValueError):
            summarize([case], rows[1:])
        rows[0]["masks"] = [[1, 1]]
        with self.assertRaises(ValueError):
            summarize([case], rows)
