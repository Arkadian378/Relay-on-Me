import importlib.util
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from relay_on_me.learning.cooperation import panel
from relay_on_me.learning.vision4_sweep import check_cases
from relay_on_me.learning.vision_sweep import episodes


@unittest.skipUnless(importlib.util.find_spec("torch"), "Requires PyTorch")
class Vision4SweepTest(unittest.TestCase):
    def test_require_three_fresh_matched_blocks(self):
        cfg = dict(seed=7, repeats=3, skip=24, cases=panel(7, 3, 24))
        check_cases(cfg)
        for kwargs in (dict(skip=23, cases=panel(7, 3, 23)), dict(repeats=1),
                       dict(cases=cfg["cases"][::-1]), dict(cases=cfg["cases"][:-1])):
            with self.assertRaises(ValueError):
                check_cases(dict(cfg, **kwargs))

    @patch("relay_on_me.learning.vision_sweep.ParallelEnv")
    def test_pool_uses_trained_version_and_rejects_mixed_models(self, pool):
        def model(version):
            return SimpleNamespace(mode="vision", state_version=version, ablation=None)

        for version in (3, 4):
            self.assertEqual(list(episodes("vision", {"a": model(version)}, [], 6)), [])
            pool.assert_called_with([], "vision", state_version=version)
        for mode, group in (("vision", {"a": model(3), "b": model(4)}),
                            ("state", {"a": model(4)})):
            with self.assertRaises(ValueError):
                list(episodes(mode, group, [], 6))
