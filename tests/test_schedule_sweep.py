import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from relay_on_me.learning.schedule_sweep import ARMS, load_models, summarize
from tests.test_evaluation_report import episode


class ScheduleReplayTest(unittest.TestCase):
    @patch("relay_on_me.learning.schedule_sweep.report")
    @patch("relay_on_me.learning.schedule_sweep.policies")
    def test_lr_only_keeps_distinct_weights_at_equal_updates(self, policies, report):
        cfg = dict(mode="state", state_version=3, seed=7, init_seed=123, ablation=None)
        paths = [Path(p) for p in ("base/checkpoints/update-000450.pt",
                                   "base/checkpoints/update-000500.pt",
                                   "lr/checkpoints/update-000500.pt")]
        results = {arm: dict(checkpoint=path.name, steps=10+i, sha256=arm)
                   for i, (arm, path) in enumerate(zip(ARMS[:3], paths))}
        report.return_value = dict(config=cfg, results=results)

        def read(files):
            path, = files
            i = paths.index(path)
            source = dict(steps=10+i, sha256=ARMS[i])
            return {path.stem: SimpleNamespace(**cfg)}, {"initial": cfg, path.stem: source}

        policies.side_effect = read
        _, models = load_models(paths[0], Path("lr"))
        self.assertEqual(tuple(models), ARMS[:3])
        self.assertIsNot(models["constant"], models["lr"])
        results["lr"]["sha256"] = "constant"
        with self.assertRaisesRegex(ValueError, "mismatch"):
            load_models(paths[0], Path("lr"))

    def test_constant_reference_and_complete_audit(self):
        case = dict(seed=5, family="office", shape="u", radio=dict(seed=42, wall_db=12))
        rows = [dict(episode(case, arm, 0, 3 if arm == "lr" else 2), steps=1, masks=[[2, 1]],
                     coordination=dict(crossing=False, ready_s=None, granted_s=None,
                                       accepted_s=None, arrived_s=None, support_steps=0))
                for arm in ARMS]
        summary, _ = summarize([case], reversed(rows))
        self.assertTrue(all(pair["right"] == "constant" for pair in summary["pairs"]))
        self.assertEqual(summary["pairs"][1]["gained"], [5])
        with self.assertRaises(ValueError):
            summarize([case], rows[1:])
        rows[0]["masks"] = [[1, 1]]
        with self.assertRaises(ValueError):
            summarize([case], rows)
