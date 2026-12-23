import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from relay_on_me.dashboard.training import evaluation_summary
from relay_on_me.learning.cooperation import REFERENCES
from relay_on_me.learning.cooperation_policies import ARMS
from relay_on_me.learning.cooperation_report import matrix, report, summarize
from tests.test_evaluation_report import episode


class CooperationReportTest(unittest.TestCase):
    def setUp(self):
        self.cases = [dict(version=2, seed=i % 20, family="office", shape="u", split="eval",
                           radio=dict(seed=i+101, wall_db=38)) for i in range(40)]
        self.sources = {f"v{v}-{s}": dict(state_version=v, init_seed=s, update=350)
                        for v, s in ((1, 7), (2, 7), (3, 42), (3, 123))}
        self.rows = []
        methods = [*REFERENCES, "v1-7", "v2-7", *("v3-"+s+arm for s in ("42", "123") for arm in ARMS)]
        for i, spec in enumerate(self.cases):
            for name in methods:
                acks = 0 if i in (0, 20) and name.endswith("-parked") else 3
                row = dict(episode(spec, name, i, acks), steps=1)
                if name not in REFERENCES:
                    row["masks"] = [[2, 1]]
                if name.startswith("v3") or name == "recovery":
                    row["coordination"] = dict(crossing=False, ready_s=None, granted_s=None,
                                               accepted_s=None, arrived_s=None, support_steps=0)
                if name.startswith("v3"):
                    row["masks"] = [[2, 3]]
                    if not name.endswith("-parked"):
                        row["actions"] = [[1, 1]]
                self.rows.append(row)

    def test_paired_cases_across_radio_streams_and_equal_update_numbers(self):
        cells = matrix(self.cases, self.sources, reversed(self.rows))
        group = summarize(cells, self.sources)
        self.assertEqual(len(group["pairs"]), 20)
        self.assertEqual(len(group["methods"]), 14)
        self.assertEqual(group["methods"]["v3-42-parked"]["changed_trajectories"], 40)
        self.assertEqual(group["methods"]["v3-42-restricted"]["changed_trajectories"], 0)
        self.assertNotIn("optional_support", group["methods"]["recovery"])
        self.assertNotIn("reward", group["methods"]["v3-42"])
        comparison = next(d for d in group["pairs"] if d["right"] == "v3-42-parked")
        self.assertEqual(comparison["both_success"], 38)
        self.assertEqual(comparison["success_pp"], 5)
        self.assertEqual([x["radio_seed"] for x in comparison["changed_cases"]], [101, 121])
        for rows in (self.rows[:-1], self.rows + self.rows[:1],
                     [dict(self.rows[0], spec=self.cases[20])] + self.rows[1:]):
            with self.assertRaises(ValueError):
                matrix(self.cases, self.sources, rows)

    @patch("relay_on_me.learning.cooperation_report.panel")
    def test_dashboard_and_csv(self, panel):
        panel.return_value = self.cases
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root/"sweeps"/"test"
            folder.mkdir(parents=True)
            (folder/"config.json").write_text(json.dumps(dict(seed=7, repeats=2, skip=3,
                                                               cases=self.cases, references=REFERENCES)))
            (folder/"policies.json").write_text(json.dumps(dict(sources=self.sources, arms=ARMS)))
            for phase in ("references", "v1", "v2", "v3"):
                with (folder/f"{phase}.jsonl").open("w") as file:
                    for row in self.rows:
                        if row["method"].startswith(phase) or (
                                phase == "references" and row["method"] in REFERENCES):
                            print(json.dumps(row), file=file)
            report("test", root)
            data = evaluation_summary(root, "test")
            self.assertEqual(data["missions"], 560)
            self.assertEqual(data["by_repeat"]["2"]["methods"]["v3-123-parked"]["successes"], 19)
            with (root/"evaluations"/"test"/"missions.csv").open(newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 560)
            self.assertEqual(rows[0]["optional_support"], "")
            self.assertIn("forced_support", rows[0])
            with (root/"evaluations"/"test"/"layouts.csv").open(newline="") as file:
                layouts = list(csv.DictReader(file))
            self.assertEqual(len(layouts), 2*20*4)
            self.assertEqual(layouts[0]["control"], "v3-42-parked")
            self.assertEqual(layouts[0]["gained"], "2")
            self.assertEqual(layouts[0]["on_site_delta"], "6")
            self.assertEqual(layouts[0]["mean_time_delta_s"], "")
            self.assertEqual(layouts[1]["both_success"], "2")
