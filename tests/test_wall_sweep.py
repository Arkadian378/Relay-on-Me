import unittest
from unittest.mock import patch
from types import SimpleNamespace

from relay_on_me.learning.wall_sweep import geometry_check, paired_cases


def block():
    return [dict(seed=i, version=2, split="eval", shape="u", family="warehouse",
                 radio=dict(seed=100+i, wall_db=38, loss=.02)) for i in range(20)]


class WallSweepTest(unittest.TestCase):
    def test_only_attenuation_changes(self):
        base = block()
        cases = paired_cases(base)
        self.assertEqual(len(cases), 40)
        for low, high in zip(cases[:20], cases[20:]):
            self.assertEqual(low["radio"]["wall_db"], 12)
            self.assertEqual(high, dict(low, radio=dict(low["radio"], wall_db=38)))
        self.assertEqual(base, cases[20:])

    def test_reject_reused_seeds_and_reserved_layouts(self):
        for cases in (block()[:-1], block()*2, [dict(block()[0], split="test")]+block()[1:]):
            with self.assertRaises(ValueError):
                paired_cases(cases)

    @patch("relay_on_me.learning.wall_sweep.build")
    def test_reject_changed_geometry(self, build):
        cases = paired_cases(block())
        build.side_effect = lambda s: SimpleNamespace(
            channel=SimpleNamespace(wall_db=s["radio"]["wall_db"]),
            spec=dict(s, base=[s["radio"]["wall_db"], 1]))
        with self.assertRaises(ValueError):
            geometry_check(cases)
