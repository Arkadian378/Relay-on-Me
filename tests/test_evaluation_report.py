import json
import tempfile
import unittest
from pathlib import Path

from relay_on_me.inspection02.mission import METHODS
from relay_on_me.learning.report import flatten, matrix, report, summarize


def episode(spec, method, case, acks, latency=3, elapsed=100):
    events = {k:dict(sha256=k, capture=1, received=latency, latency_s=latency, confirmed=1+latency,
                     ack_at_panel=True) for k in "ABC"[:acks]}
    return dict(case=case, spec=spec, method=method, events=events, acks=acks, actions=[[1,0]],
                outcome="success" if acks == 3 else "timeout", elapsed_s=elapsed if acks == 3 else 180,
                reward=0, distance_m=dict(Scout=15, Relay=0),
                coverage=dict(above_threshold_fraction=.6, below_threshold_s=40,
                              longest_below_threshold_s=20))


class ReportTest(unittest.TestCase):
    def setUp(self):
        cases = [dict(version=2, seed=i, family="office", shape="u", split="eval",
                      radio=dict(seed=42+i, wall_db=12 if i else 38)) for i in range(4)]
        self.config = dict(mode="state", seed=7, methods=["initial", "initial-parked"], cases=cases)
        self.rows = []
        for i, spec in enumerate(cases):
            self.rows.append(episode(spec, "initial", i, [3,0,3,1][i], latency=2))
            self.rows.append(episode(spec, "initial-parked", i, [1,3,3,0][i], elapsed=95))
            self.rows.extend(episode(spec, method, i, 0) for method in METHODS)

    def test_denominators_joint_success_and_matched_panels(self):
        summary = summarize(matrix(self.config, reversed(self.rows)))
        delta = summary["pairs"][0]
        self.assertEqual((delta["gained"], delta["lost"]), ([0], [1]))
        self.assertEqual((delta["both_failed"], delta["both_success"]), (1,1))
        self.assertEqual((delta["shared_acks"], delta["latency_s"]), (4,-1))
        self.assertEqual((delta["success_pp"], delta["time_s"]), (0,5))
        self.assertEqual(summary["methods"]["initial"]["success_rate"], .5)
        self.assertIsNone(summary["methods"]["return"]["time_s"])
        self.assertIsNone(summary["pairs"][1]["latency_s"])

    def test_incomplete_duplicate_mismatched_and_invalid_intervention(self):
        wrong = dict(self.rows[0], spec=dict(self.rows[0]["spec"],radio=dict(seed=1)))
        for rows in (self.rows[:-1], self.rows+self.rows[:1], [wrong]+self.rows[1:],
                     [dict(self.rows[0], acks=2)]+self.rows[1:],
                     [self.rows[0],dict(self.rows[1], actions=[[1,3]])]+self.rows[2:]):
            with self.assertRaises(ValueError):
                matrix(self.config, rows)

    def test_timeout_milestones_and_trailing_scout_holds(self):
        trial = episode(self.config["cases"][0], "initial", 0, 2)
        trial["actions"] = [[0,0],[1,0],[0,2],[0,0]]
        self.assertEqual(flatten(trial)["timeout_stage"], "capture")
        self.assertEqual(flatten(trial)["final_scout_hold_steps"], 2)
        trial["events"]["C"] = dict(sha256="C", capture=155)
        self.assertEqual(flatten(trial)["timeout_stage"], "delivery")
        trial["events"]["C"]["received"] = 179.4
        self.assertEqual(flatten(trial)["timeout_stage"], "ack")
        self.assertIsNone(flatten(self.rows[0])["timeout_stage"])

    def test_write_and_read_summaries_with_failed_trials(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"config.json").write_text(json.dumps(self.config))
            for filename, reference in [("episodes.jsonl",False), ("references.jsonl",True)]:
                (folder/filename).write_text("\n".join(json.dumps(r) for r in self.rows
                                            if (r["method"] in METHODS) == reference))
            data = report(folder)
            self.assertEqual(json.loads((folder/"summary.json").read_bytes()), data)
            self.assertEqual(len((folder/"missions.csv").read_text().splitlines()), 29)
            self.assertEqual(data["by_wall_db"]["38"]["methods"]["initial"]["count"], 1)
            self.assertEqual(data["by_family"]["office"]["methods"]["direct"]["timeouts"], 4)
