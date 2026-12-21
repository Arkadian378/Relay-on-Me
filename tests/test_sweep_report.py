import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from relay_on_me.dashboard.training import monitor
from relay_on_me.learning.sweep_report import assemble, behavior, report, summarize
from tests.test_evaluation_report import episode


class SweepReportTest(unittest.TestCase):
    def setUp(self):
        self.specs = [dict(version=2, seed=i%20, family="office", shape="u", split="eval",
                           radio=dict(seed=i+17, wall_db=38)) for i in range(40)]
        self.rows = []
        for i, spec in enumerate(self.specs):
            for method in ("baseline","baseline-parked","candidate","candidate-parked","return"):
                acks = 3 if method == "candidate" or i not in (0,20) else 0
                self.rows.append(dict(episode(spec, method, i, acks), steps=1))

    def test_strict_cases_and_repeated_seeds(self):
        cells = assemble(self.specs, reversed(self.rows))
        results = summarize(cells)
        delta = next(p for p in results["pairs"] if p["left"]=="candidate" and p["right"]=="baseline")
        self.assertEqual(delta["gained"], [0,0])
        self.assertEqual([r["radio_seed"] for r in delta["changed_cases"]], [17,37])
        self.assertEqual(delta["success_pp"], 5)
        self.assertNotIn("reward", results["methods"]["candidate"])
        for rows in (self.rows[:-1], self.rows + self.rows[:1],
                     [dict(self.rows[0], spec=self.specs[20])]+self.rows[1:]):
            with self.assertRaises(ValueError):
                assemble(self.specs, rows)

    def test_ack_boundary_and_direction_memory(self):
        actions = [[i,0] for i in [0,0,1,2,0,0,0,3,0,1,3,2,1]]
        counts = behavior(actions, dict(A=dict(capture=3, confirmed=6), B=dict(capture=11)))
        self.assertEqual(counts, dict(idle_steps=4, longest_idle=2, switches=2, repeated_switches=1))

    @patch("relay_on_me.learning.sweep_report.scenarios")
    def test_files_and_summaries(self, cases):
        cases.return_value = self.specs
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root/"sweeps"/"test"
            folder.mkdir(parents=True)
            (folder/"config.json").write_text(json.dumps(dict(seed=7, repeats=2, cases=self.specs)))
            for phase in ("baseline","candidate"):
                (folder/f"{phase}.json").write_text(json.dumps(dict(update=40)))
                (folder/f"{phase}.done").touch()
                rows = [r for r in self.rows if r["method"].startswith("candidate") == (phase=="candidate")]
                (folder/f"{phase}.jsonl").write_text("\n".join(map(json.dumps,rows)))
            result = report("test", root)
            self.assertEqual(result["missions"], 200)
            self.assertEqual(result["by_repeat"]["2"]["methods"]["baseline"]["successes"], 19)
            self.assertEqual(result["overall"]["methods"]["candidate"]["successes"], 40)
            self.assertEqual(len((root/"evaluations/test/missions.csv").read_text().splitlines()),201)
            self.assertEqual(monitor(root, {})["evaluation"], result)
            result["repeats"] = 1
            (root/"evaluations/test/summary.json").write_text(json.dumps(result))
            self.assertIsNone(monitor(root,{})["evaluation"])
