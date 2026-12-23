import unittest

from relay_on_me.inspection02.state3 import SUPPORT
from relay_on_me.learning.decision_audit import audit, first_intervention


def mission():
    bit = 1 << SUPPORT
    return dict(method="v3-7", steps=4, elapsed_s=4,
                actions=[[1, 0], [1, SUPPORT], [0, 0], [0, SUPPORT]],
                masks=[[3, bit+1], [2, bit+1], [1, 1], [3, bit]],
                coordination=dict(support_steps=2, crossing=True, ready_s=1.5,
                                  granted_s=2.1, accepted_s=2.6, arrived_s=3.9))


class DecisionAuditTest(unittest.TestCase):
    def test_intervention_preserves_prefix_and_simultaneous_scout_choice(self):
        mobile = dict(mission(), spec={}, case=1)
        restricted = dict(mission(), method="v3-7-restricted", spec={}, case=1)
        restricted["actions"][1][1] = 0
        self.assertEqual(first_intervention(mobile, restricted), 1)
        restricted["actions"][1][0] = 0
        with self.assertRaises(ValueError):
            first_intervention(mobile, restricted)
        restricted["actions"][1][0] = 1
        restricted["masks"][0][1] = 1
        with self.assertRaises(ValueError):
            first_intervention(mobile, restricted)

    def test_choice_denominator_and_mandatory_steps(self):
        row = audit(mission(), 3)
        self.assertEqual(row["support_opportunities"], 2)
        self.assertEqual(row["optional_support"], 1)
        self.assertEqual(row["forced_support"], 1)
        self.assertEqual(row["first_support_s"], 1)
        self.assertEqual(row["scout_choices"], 2)
        self.assertEqual(row["scout_optional_holds"], 1)

    def test_reject_bad_interventions_and_masks(self):
        for suffix in ("-parked", "-restricted"):
            with self.assertRaises(ValueError):
                audit(dict(mission(), method="v3-7"+suffix), 3)
        for mask in (0, 1, 256, -1):
            row = mission()
            row["masks"][1][1] = mask
            with self.assertRaises(ValueError):
                audit(row, 3)

    def test_reject_invalid_or_incomplete_timeline(self):
        for key, value in (("ready_s", 1), ("granted_s", None), ("accepted_s", 2),
                           ("arrived_s", 5), ("crossing", False), ("support_steps", 3)):
            row = mission()
            row["coordination"][key] = value
            with self.assertRaises(ValueError):
                audit(row, 3)
