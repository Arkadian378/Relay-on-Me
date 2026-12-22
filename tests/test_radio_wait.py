import unittest
from unittest.mock import Mock

from relay_on_me.diagnostics.radio_wait import check_prefix, intervene
from relay_on_me.inspection02.scout_rules import ADVANCE, HOLD


class WaitTest(unittest.TestCase):
    def test_only_first_eligible_decision_is_replaced(self):
        view = Mock()
        events = {"A":dict(capture=10., confirmed=15.), "B":dict(capture=30.)}
        for v in ("policy", "A"):
            self.assertEqual(intervene(events, 31., v, view, ADVANCE), ADVANCE)
        for t in (11,30,32):
            self.assertEqual(intervene(events, t, "AB", view, ADVANCE), ADVANCE)
        view.decode.assert_not_called()
        self.assertEqual(intervene(events, 31., "AB", view, ADVANCE), HOLD)
        view.decode.assert_called_once_with(HOLD)
        view.decode.side_effect = ValueError
        with self.assertRaises(ValueError):
            intervene(events, 31., "B", view, ADVANCE)

    def test_compare_to_first_change_including_its_radio_sample(self):
        base = dict(changes=[], trace=[dict(actions=[1,2])], samples=[0,1])
        probe = dict(changes=[0], trace=[dict(actions=[0,2], selected=1)], samples=[0,2])
        check_prefix(base, probe)
        with self.assertRaises(RuntimeError):
            check_prefix(base, dict(probe, samples=[3,2]))
        with self.assertRaises(RuntimeError):
            check_prefix(base, dict(probe, changes=[]))
