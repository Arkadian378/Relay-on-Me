import unittest

from relay_on_me.diagnostics.radio_report import isolated_ack, summary, verify
from relay_on_me.diagnostics.radio_wait import VARIANTS
from relay_on_me.radio import Channel


class RadioReportTest(unittest.TestCase):
    def test_isolation_uses_only_samples_after_capture_until_stop(self):
        spec = dict(radio=dict(seed=7,loss=0))
        run = dict(panels={"C":dict(chunks=1,capture=1.)},
                   samples=[dict(t=i/10,sr=-40,rb=-40) for i in range(15)])
        self.assertEqual(isolated_ack(run,"C",spec,Channel(())),1.4)
        run["samples"][12]["rb"] = -150
        self.assertIsNone(isolated_ack(run,"C",spec,Channel(())))

    def test_summary_pairs_time_only_on_shared_successes(self):
        def row(outcome,t):
            return dict(outcome=outcome,elapsed_s=t,panels={})
        original = {v:row("success",120) for v in VARIANTS}
        rows = [dict(original,A=row("timeout",180)),dict(original,A=row("success",126))]
        self.assertEqual(summary(rows)["A"]["delta_time_s"],6)
        self.assertEqual(summary(rows)["A"]["lost"],1)
        self.assertEqual(summary(rows)["A"]["panels"]["C"]["captures"],0)

    def test_archive_must_match_action_and_ack(self):
        original = dict(spec={},events={"A":dict(capture=1)},outcome="timeout",
                        elapsed_s=180,actions=[[1,0]])
        control = dict(trace=[dict(actions=[1,0])],panels={"A":dict(capture=1,queue_s=0)},
                       outcome="timeout",elapsed_s=180)
        verify(control,original,{})
        with self.assertRaises(ValueError):
            verify(dict(control,trace=[]),original,{})
        control["panels"]["A"]["confirmed"] = 10
        with self.assertRaises(ValueError):
            verify(control,original,{})
