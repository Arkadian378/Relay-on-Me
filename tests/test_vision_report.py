import unittest

from relay_on_me.learning.vision_report import details, idle_option, summarize
from relay_on_me.learning.vision_sweep import MODES, SEEDS
from tests.test_evaluation_report import episode


def mission(case, method, count):
    row = episode(case, method, 0, count)
    for i, event in enumerate(row["events"].values()):
        event.update(capture=1+4*i, received=3+4*i, confirmed=4+4*i)
    actions = [2 if t in range(1, count*4, 4) else 0 for t in range(12)]
    return dict(row, actions=[[a, 0] for a in actions], steps=12,
                masks=[[5 if a == 2 else 3, 1] for a in actions],
                coordination=dict(crossing=False, ready_s=None, granted_s=None,
                                  accepted_s=None, arrived_s=None, support_steps=0),
                telemetry=[dict(scout_error_m=0., relay_error_m=0., target_m=1., estimate_m=1.)
                           for _ in actions])


class VisionReportTest(unittest.TestCase):
    def setUp(self):
        self.case = dict(seed=5, family="office", shape="u", radio=dict(seed=42, wall_db=12))
        self.rows = [mission(self.case, f"{mode}-{seed}", 2 if (mode, seed)==("vision", 7) else 3)
                     for mode in MODES for seed in SEEDS]

    def test_idle_only_before_last_capture_and_without_pending_ack(self):
        row = self.rows[1]
        self.assertTrue(idle_option(row, 0))
        self.assertFalse(idle_option(row, 3))
        self.assertTrue(idle_option(row, 4))
        self.assertFalse(idle_option(row, 10))
        self.assertEqual(details(row)["idle_choices"], 3)
        row["masks"][0][0] = 1
        self.assertEqual(details(row)["first_idle_s"], 4)

    def test_seed_pairing_and_incomplete_missions(self):
        result, rows = summarize([self.case], reversed(self.rows))
        self.assertEqual(len(rows), 10)
        total = result["overall"]
        self.assertEqual(total["vision"]["timeout_stages"]["capture"], 1)
        self.assertEqual(total["delta"]["shared_C"], 4)
        self.assertEqual(total["delta"]["changed_cases"][0]["init_seed"], 7)
        self.assertEqual(total["delta"]["lost"], [5])
        self.assertIsNone(result["by_init_seed"]["7"]["delta"]["capture_delay_s"])
        with self.assertRaises(ValueError):
            summarize([self.case], self.rows[:-1])

    def test_reject_incomplete_sensor_trace_and_wrong_shutter(self):
        self.rows[0]["telemetry"].pop()
        with self.assertRaisesRegex(ValueError, "pose trace"):
            details(self.rows[0])
        self.rows[1]["actions"][1][0] = 0
        with self.assertRaisesRegex(ValueError, "Shutter"):
            details(self.rows[1])
