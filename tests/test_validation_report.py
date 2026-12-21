import unittest

from relay_on_me.learning.validation_report import compare, ranking_key
from tests.test_evaluation_report import episode


class ValidationReportTest(unittest.TestCase):
    def setUp(self):
        self.specs = [dict(version=2, seed=i, family="office", shape="u", split="eval",
                           radio=dict(seed=i+17, wall_db=38)) for i in range(2)]
        self.entry = dict(checkpoint="update-000010.pt", count=2, acks=1.5, success_rate=.5,
                          episodes=[episode(s, "mobile", i, 3*i) for i,s in enumerate(self.specs)])
        for row in self.entry["episodes"]:
            del row["actions"]

    def test_ranking_priorities_and_ties(self):
        base = dict(update=10, successes=5, total_on_site=2, latency_s=10)
        rows = [dict(base, successes=4, total_on_site=12, update=1),
                dict(base, latency_s=1, total_on_site=1, update=2),
                dict(base, latency_s=None, update=3), dict(base, latency_s=11, update=4),
                dict(base, update=11), base, dict(base, successes=6, update=12)]
        self.assertEqual([r["update"] for r in sorted(rows, key=ranking_key)], [12,10,11,4,3,2,1])

    def test_aggregate_from_events_and_keep_failures(self):
        row, = compare([self.entry], self.specs)
        self.assertEqual((row["successes"], row["total_acks"], row["total_on_site"]), (1,3,3))
        self.assertEqual(row["failed_maps"], [0])
        self.assertEqual(row["timeout_stages"]["capture"], 1)
        self.assertEqual(row["time_s"], 100)

    def test_reject_incomplete_or_unmatched_runs(self):
        for entries in ([], [self.entry]*2, [dict(self.entry, count=1)],
                        [dict(self.entry, success_rate=1)], [dict(self.entry, acks=2)]):
            with self.assertRaises(ValueError):
                compare(entries, self.specs)
        for key, value in (("radio", dict(seed=3, wall_db=38)), ("split", "test"), ("split", "ood")):
            with self.assertRaises(ValueError):
                compare([self.entry], [dict(s, **{key:value}) for s in self.specs])
