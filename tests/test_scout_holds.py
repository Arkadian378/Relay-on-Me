import unittest
from unittest.mock import patch

from relay_on_me.diagnostics.scout_holds import longest_hold, replay, summarize


def trace():
    return [dict(t=i, executed=action, panel="B", distance_m=1., peer_valid=i==2,
                 legal=["hold", "advance"], prob={"hold":.51}, observation=[i])
            for i, action in enumerate(("hold", "advance", "hold", "hold"))]


class ScoutHoldTest(unittest.TestCase):
    def test_only_trailing_holds_contribute(self):
        rows = trace()
        result = summarize(rows)
        self.assertEqual((result["start_s"], result["steps"], result["fresh_peer_steps"]), (2,2,1))
        self.assertEqual(result["legal_counts"], {"hold":2, "advance":2, "capture":0, "return":0})
        self.assertEqual(summarize(rows[:2]), dict(steps=0))

    @patch("relay_on_me.diagnostics.scout_holds.rollout")
    def test_longest_hold_can_precede_the_final_action(self, run):
        rows = trace() + [dict(trace()[1], t=4)]
        longest = longest_hold(rows)
        self.assertEqual((longest["start_s"], longest["steps"]), (2,2))
        self.assertEqual(longest_hold(rows[1:2]), dict(steps=0))
        self.assertEqual(longest_hold(rows[:3])["start_s"], 0)
        original = dict(trace=rows, outcome="timeout", final_hold=summarize(rows), longest_hold=longest)
        run.side_effect = [original, dict(trace=rows[:2]+[dict(rows[2], executed="advance")])]
        replay(None, None, True, longest=True)
        run.assert_called_with(None, None, (2, 1))

    @patch("relay_on_me.diagnostics.scout_holds.rollout")
    def test_probe_only_changes_the_first_final_hold(self, run):
        rows = trace()
        original = dict(trace=rows, outcome="timeout", final_hold=summarize(rows))
        changed = trace()
        changed[2]["executed"] = "advance"
        run.side_effect = [original, dict(trace=changed)]
        result = replay(None, None, True)
        run.assert_called_with(None, None, (2, 1))
        self.assertEqual(result["probe"]["trace"], changed)
        changed[1]["executed"] = "hold"
        run.side_effect = [original, dict(trace=changed)]
        with self.assertRaisesRegex(RuntimeError, "diverged"):
            replay(None, None, True)

    @patch("relay_on_me.diagnostics.scout_holds.rollout")
    def test_no_intervention_on_success_or_when_only_hold_is_legal(self, run):
        for outcome, legal in (("success", ["advance","hold"]), ("timeout", ["hold"])):
            rows = trace()
            rows[2]["legal"] = legal
            run.return_value = dict(trace=rows, outcome=outcome, final_hold=summarize(rows))
            self.assertNotIn("probe", replay(None, None, True))
        self.assertEqual(run.call_count, 2)
