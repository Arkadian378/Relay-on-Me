import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from relay_on_me.dashboard.training import evaluation_summary
from relay_on_me.learning.ablation_sweep import VARIANTS, validate_sources
from relay_on_me.learning.evaluate import digest
from relay_on_me.learning.stability_report import matrix, pooled, report
from tests.test_ablation_sweep import sources
from tests.test_evaluation_report import episode


class StabilityTest(unittest.TestCase):
    def setUp(self):
        self.src = sources()
        self.cases = [dict(version=2, seed=10, split="eval", shape="u", family="office",
                           radio=dict(seed=i, wall_db=38)) for i in (101, 102)]
        self.rows = []
        for label, src in self.src.items():
            src["update"] = src["steps"]//10
            for i, spec in enumerate(self.cases):
                acks = 2 if label == "full-7-final" and i == 1 else 3
                self.rows.append(dict(episode(spec, label, i, acks), steps=1, masks=[[2, 1]],
                                      coordination=dict(crossing=False, ready_s=None, granted_s=None,
                                                        accepted_s=None, arrived_s=None, support_steps=0)))

    def test_paired_changes_and_shared_endpoint(self):
        cells = matrix(self.cases, self.src, reversed(self.rows))
        data = pooled(cells, *validate_sources(self.src))
        self.assertEqual(len(data["totals"]), 6)
        self.assertEqual(len(data["pairs"]), 9)
        self.assertEqual(sum(r["count"] for r in data["totals"]), 12)
        self.assertEqual(sum(map(len, cells.values())), 10)
        full = next(r for r in data["pairs"] if r["left"] == "full/selected" and r["right"] == "full/final")
        self.assertEqual(full["gained"], [10])
        self.assertEqual(full["changed_cases"][0]["radio_seed"], 102)
        self.assertEqual(full["changed_cases"][0]["init_seed"], 7)
        self.assertEqual(full["both_success"], 1)

    def test_wrong_arm_or_incomplete_case(self):
        for rows in (self.rows[:-1], self.rows + self.rows[:1],
                     [dict(self.rows[0], spec=self.cases[1])]+self.rows[1:]):
            with self.assertRaises(ValueError):
                matrix(self.cases, self.src, rows)
        row = next(r for r in self.rows if r["method"].startswith("no-support"))
        row["masks"] = [[2, 129]]
        with self.assertRaises(ValueError):
            matrix(self.cases, self.src, self.rows)
        row["masks"] = [[2, 1]]
        row["coordination"]["crossing"] = True
        with self.assertRaises(ValueError):
            matrix(self.cases, self.src, self.rows)

    @patch("relay_on_me.learning.stability_report.panel")
    def test_publish_only_verified_matrix(self, panel):
        panel.return_value = self.cases
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root/"sweeps"/"test"
            folder.mkdir(parents=True)
            for src in self.src.values():
                path = root/"training"/src["run"]/"checkpoints"/str(src["update"])
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"weights")
                src.update(file=path.name, sha256=digest(path))
            (folder/"config.json").write_text(json.dumps(dict(sources=self.src, cases=self.cases,
                                                               skip=6, repeats=1, seed=7)))
            for variant in VARIANTS:
                with (folder/f"{variant}.jsonl").open("w") as file:
                    for row in self.rows:
                        if self.src[row["method"]]["variant"] == variant:
                            print(json.dumps(row), file=file)
            report("test", root)
            self.assertEqual(evaluation_summary(root, "test")["missions"], 10)
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                report("test", root)
