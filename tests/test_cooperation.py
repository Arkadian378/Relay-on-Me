import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from relay_on_me.learning.cooperation import panel, record
from relay_on_me.learning.evaluate import eval_cases
from relay_on_me.learning.radio_sweep import scenarios


class PanelTest(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("torch"), "Trainer schedule requires Torch")
    def test_reserved_streams_and_matching_layouts(self):
        original = eval_cases(7, 20)
        used = {s["radio"]["seed"] for s in original + scenarios(7, 3)}
        cases = panel(7, 3, 3)
        seeds = {s["radio"]["seed"] for s in cases}
        self.assertEqual(len(seeds), 60)
        self.assertTrue(used.isdisjoint(seeds))
        for i, spec in enumerate(cases):
            old = original[i % 20]
            self.assertEqual(dict(spec, radio=dict(spec["radio"], seed=old["radio"]["seed"])), old)
        for repeats, skip in ((1, -1), (0, 3), (98, 3)):
            with self.assertRaises(ValueError):
                panel(7, repeats, skip)

    def test_exclusive_log_preserves_partial_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"phase.jsonl"
            with self.assertRaises(ValueError):
                record(path, [{"case": 0}], 2)
            with self.assertRaises(FileExistsError):
                record(path, [], 0)
            self.assertEqual(json.loads(path.read_text()), {"case": 0})
