from collections import Counter
import unittest
from unittest.mock import patch

from relay_on_me.inspection02.environments import FAMILIES, manifest
from relay_on_me.learning.final_sweep import ARMS, DRAWS, SEEDS, frozen, load, panel


class FrozenPanelTest(unittest.TestCase):
    def test_complete_disjoint_balanced_panel(self):
        cases = frozen()["cases"]
        self.assertEqual(len({s["radio"]["seed"] for s in cases}), 120)
        self.assertTrue(all(2**30 <= s["radio"]["seed"] < 2**31 for s in cases))
        self.assertEqual({s["split"] for s in cases}, {"test", "ood"})
        for split, size in (("test", 30), ("ood", 10)):
            layouts = [s for s in manifest(2) if s["split"] == split]
            rows = [s for s in cases if s["split"] == split]
            self.assertEqual(len(rows), size * DRAWS)
            for i in range(DRAWS):
                block = rows[i*size:(i+1)*size]
                self.assertEqual([{k:v for k,v in s.items() if k != "radio"} for s in block], layouts)
                counts = Counter((s["family"], s["radio"]["wall_db"]) for s in block)
                self.assertEqual(counts, {(f,w): size//10 for f in FAMILIES for w in (12,38)})
            for i in range(size):
                self.assertEqual({s["radio"]["wall_db"] for s in rows[i::size]}, {12,38})

    def test_no_drift_in_panel_or_weights(self):
        cfg = frozen()
        for arm, _, _ in ARMS:
            self.assertEqual(set(cfg["sources"][arm]), set(map(str, SEEDS)))
        with patch("relay_on_me.learning.final_sweep.panel", return_value=panel()[::-1]):
            with self.assertRaisesRegex(ValueError, "manifest changed"):
                frozen()
        with patch("relay_on_me.learning.final_sweep.digest", return_value="changed"):
            with self.assertRaisesRegex(ValueError, "frozen weights"):
                load(cfg)
