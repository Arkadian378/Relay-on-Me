import unittest

from relay_on_me.diagnostics.vision_delivery import blocked_panel, select, source
from relay_on_me.learning.vision_sweep import SEEDS


class DeliveryTest(unittest.TestCase):
    def test_reconstruct_version_and_reject_wrong_control(self):
        cfg = dict(arms=dict(vision4=dict(group="vision4", override=False),
                             corrected=dict(group="vision3", override=True)))
        self.assertEqual(source({}, None), ("missions.jsonl", 3))
        self.assertEqual(source(cfg, "vision4"), ("vision4.jsonl", 4))
        self.assertEqual(source(cfg, "corrected"), ("corrected.jsonl", 3))
        for arm in (None, "state3", "vision3"):
            with self.assertRaises(ValueError):
                source(cfg, arm)
        cfg["arms"]["vision4"]["group"] = "vision3"
        with self.assertRaises(ValueError):
            source(cfg, "vision4")

    def test_wait_for_ack_before_next_photo(self):
        events = dict(A=dict(confirmed=10), B=dict(received=80), C={})
        self.assertEqual(blocked_panel(events), "B")
        events["B"]["confirmed"] = 81
        self.assertEqual(blocked_panel(events), "C")
        events["C"]["confirmed"] = 129
        self.assertIsNone(blocked_panel(events))

    def test_delivery_and_all_controls_share_case_and_stream(self):
        cases = [dict(split="eval", radio=dict(seed=i)) for i in (0, 1)]
        rows = [dict(method=f"vision-{s}", case=i, spec=spec,
                     outcome="timeout" if s == 7 else "success",
                     events=dict(A={}, B={}) if i == 1 and s == 7 else dict(A={}, B={}, C={}))
                for i, spec in enumerate(cases) for s in SEEDS]
        self.assertEqual(select(cases, rows), rows[:5])
        with self.assertRaises(ValueError):
            select(cases, rows[1:])
        rows[0]["spec"] = cases[1]
        with self.assertRaises(ValueError):
            select(cases, rows)
