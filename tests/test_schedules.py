import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from relay_on_me.learning.schedules import Annealing
from tests.test_trainer import ShortPool


@unittest.skipUnless(importlib.util.find_spec("torch"), "Training requires torch")
class ScheduleTest(unittest.TestCase):
    def test_linear_interpolation_and_limits(self):
        from relay_on_me.learning.trainer import Config
        cfg = Config(lr=.001, entropy=.02)
        linear = Annealing(100, 300, .0002, .01)
        self.assertEqual(linear.at(cfg, 50), cfg)
        self.assertAlmostEqual(linear.at(cfg, 200).lr, .0006)
        self.assertAlmostEqual(linear.at(cfg, 200).entropy, .015)
        self.assertEqual(linear.at(cfg, 500).lr, .0002)
        self.assertEqual(Annealing(0, 5, entropy_end=0).at(cfg, 5).lr, cfg.lr)
        for args in ((1, 1, .1), (0, 1), (0, 2, 0), (0, 1, None, -1), (0, None, .01)):
            with self.assertRaises(ValueError):
                Annealing(*args)

    @patch("relay_on_me.learning.trainer.ParallelEnv", ShortPool)
    def test_resume_inherits_curve_and_adam(self):
        import torch
        from relay_on_me.learning.trainer import Config, train
        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        with tempfile.TemporaryDirectory() as tmp:
            options = dict(root=Path(tmp), eval_episodes=0, save_every=1)
            path = train("continuous", config=Config(workers=2, epochs=1), updates=3,
                         annealing=Annealing(5, 15, .0001, .004), **options)
            first = path.with_name("update-000001.pt")
            resumed = train("resumed", updates=2, resume=first, **options)
            a, b = [torch.load(p, weights_only=True) for p in (path, resumed)]
            for k in ("model", "optimizer", "cpu_rng"):
                torch.testing.assert_close(a[k], b[k], atol=0, rtol=0)
            self.assertEqual(b["optimizer"]["param_groups"][0]["lr"], .0001)
            records = [json.loads(x) for x in (Path(tmp)/"resumed"/"episodes.jsonl").read_text().splitlines()]
            self.assertAlmostEqual(records[0]["entropy"], .007)
            self.assertAlmostEqual(records[1]["entropy"], .004)
            with self.assertRaises(ValueError):
                train("changed", resume=first, annealing=Annealing(5, 15, .0002), **options)
