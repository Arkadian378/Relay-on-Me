import unittest

from relay_on_me.learning.vision4_report import summarize
from relay_on_me.learning.vision_sweep import SEEDS
from relay_on_me.learning.vision4_view import render
from tests.test_vision_report import mission


class Vision4ReportTest(unittest.TestCase):
    def setUp(self):
        self.spec = dict(seed=5, family="office", shape="u", radio=dict(seed=42, wall_db=12))
        self.rows = {}
        for arm in ("vision3", "corrected", "vision4", "state3"):
            mode = "state" if arm == "state3" else "vision"
            self.rows[arm] = []
            for seed in SEEDS:
                r = mission(self.spec, f"{mode}-{seed}", 0 if arm == "vision3" else 3)
                if arm in ("vision4", "corrected"):
                    for t in (0, 4, 8):
                        r["actions"][t][0] = 1
                if arm == "vision4":
                    for t in (0, 1, 4, 5, 8, 9):
                        r["masks"][t][0] &= ~1
                self.rows[arm].append(r)

    def test_matched_rows_and_pairs_are_independent_of_order(self):
        self.rows["vision4"].reverse()
        result, rows = summarize([self.spec], self.rows)
        self.assertEqual(len(rows), 20)
        self.assertEqual(result["corrected_missions"], 5)
        pairs = result["overall"]["pairs"]
        self.assertEqual(len(pairs), 6)
        self.assertEqual(pairs["vision4_vs_vision3"]["success_pp"], 100)
        self.assertEqual(pairs["vision4_vs_corrected"]["both_success"], 5)
        self.assertEqual(result["by_init_seed"]["7"]["methods"]["vision4"]["count"], 1)
        self.rows["state3"].pop()
        with self.assertRaisesRegex(ValueError, "Missing mission"):
            summarize([self.spec], self.rows)

    def test_view_includes_subsets_and_escapes_layout_labels(self):
        self.spec["family"] = "lab <test>"
        result, rows = summarize([self.spec], self.rows)
        doc = render(result, rows, 24)
        self.assertIn("Radio block · 25", doc)
        self.assertIn("5/5 · 100.0%", doc)
        self.assertIn("0/5 · 0.0%", doc)
        self.assertIn("Lab &lt;Test&gt; 5", doc)
        self.assertEqual(doc.count("<option "), doc.count("<section"))
        self.assertEqual(doc.count("<section>"), 1)

    def test_reject_legal_idle_even_when_actor_moves(self):
        self.rows["vision4"][0]["masks"][0][0] |= 1
        with self.assertRaisesRegex(ValueError, "still legal"):
            summarize([self.spec], self.rows)

    def test_reject_mismatched_override_prefix(self):
        self.rows["corrected"][0]["masks"][0][0] = 2
        with self.assertRaisesRegex(ValueError, "before intervention"):
            summarize([self.spec], self.rows)
