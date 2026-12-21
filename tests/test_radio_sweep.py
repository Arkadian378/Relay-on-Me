import importlib.util
import unittest

from relay_on_me.learning.evaluate import eval_cases
from relay_on_me.learning.radio_sweep import scenarios


@unittest.skipUnless(importlib.util.find_spec("torch"), "Optional trainer dependencies required")
class RadioSweepTest(unittest.TestCase):
    def test_paired_fresh_streams_and_fixed_layouts(self):
        base = eval_cases(7, 20)
        cases = scenarios(7, 3)
        self.assertEqual(len(cases), 60)
        self.assertEqual(cases[:40], scenarios(7, 2))
        used = {s["radio"]["seed"] for s in base}
        for i, spec in enumerate(cases):
            expected = base[i % 20]
            seed = spec["radio"]["seed"]
            self.assertTrue(2**30 <= seed < 2**31)
            self.assertNotIn(seed, used)
            used.add(seed)
            self.assertEqual(dict(spec, radio=dict(spec["radio"], seed=expected["radio"]["seed"])),
                             expected)
        with self.assertRaises(ValueError):
            scenarios(7, 0)
