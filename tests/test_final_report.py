import unittest

from relay_on_me.learning.final_report import collect_rows, summarize, verify
from relay_on_me.learning.final_sweep import ARMS, SEEDS, frozen
from relay_on_me.learning.final_view import render
from tests.test_vision_report import mission


class FinalReportTest(unittest.TestCase):
    def setUp(self):
        self.cases = [dict(seed=seed, family="office", shape="u", split=split,
                           radio=dict(seed=i, wall_db=12))
                      for i, (seed, split) in enumerate([(10, "test"), (11, "test")]*3 + [(12, "ood")]*3)]
        self.rows = {}
        for arm, mode, version in ARMS:
            records = []
            for seed in SEEDS:
                for i, case in enumerate(self.cases):
                    fail = (mode == "state" and seed == 7 and i == 6)
                    r = mission(case, f"{mode}-{seed}", 2 if fail else 3)
                    r["case"] = i
                    if version == 4:
                        for t in (0, 4, 8):
                            r["actions"][t][0] = 1
                            r["masks"][t][0] = 2
                            r["masks"][t+1][0] = 4
                    records.append(r)
            self.rows[arm] = records

    def test_separate_denominators_draws_and_pairing(self):
        self.rows["vision4"].reverse()
        groups = collect_rows(self.cases, self.rows)
        summary = summarize(groups)
        self.assertEqual(list(summary), ["test", "ood"])
        self.assertEqual(summary["test"]["overall"]["methods"]["vision4"]["count"], 30)
        self.assertEqual(summary["ood"]["overall"]["methods"]["state3"]["successes"], 14)
        self.assertEqual(summary["ood"]["overall"]["pairs"]["vision4_vs_state3"]["gained"], [12])
        for split, count in (("test", 10), ("ood", 5)):
            self.assertEqual(set(summary[split]["by_repeat"]), {"1", "2", "3"})
            for draw in summary[split]["by_repeat"].values():
                self.assertEqual(draw["methods"]["vision4"]["count"], count)

    def test_view_has_independent_splits_and_no_development_controls(self):
        groups = collect_rows(self.cases, self.rows)
        doc = render(summarize(groups), [r for g in groups.values() for r in g])
        self.assertIn("Test / All layouts", doc)
        self.assertIn("OOD / Map · 12", doc)
        self.assertIn("14/15 ·", doc)
        self.assertNotIn("Vision v3", doc)
        self.assertEqual(doc.count("<option "), doc.count("<section"))
        self.assertEqual(doc.count("<section>"), 1)

    def test_reject_missing_duplicate_or_unmatched_trajectories(self):
        for records in (self.rows["state3"][:-1], self.rows["state3"]*2):
            with self.assertRaises(ValueError):
                collect_rows(self.cases, dict(self.rows, state3=records))
        self.rows["vision4"][0]["spec"] = self.cases[1]
        with self.assertRaises(ValueError):
            collect_rows(self.cases, self.rows)

    def test_reject_protocol_and_mask_changes(self):
        with self.assertRaisesRegex(ValueError, "protocol"):
            verify(dict(frozen(), workers=1))
        self.rows["vision4"][0]["masks"][0][0] = 3
        with self.assertRaisesRegex(ValueError, "idle"):
            collect_rows(self.cases, self.rows)
