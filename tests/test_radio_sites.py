import unittest

from relay_on_me.diagnostics.radio_sites import compare
from relay_on_me.inspection02.environments import build, manifest


class SiteTest(unittest.TestCase):
    def test_warehouse_preserves_original_grid(self):
        spec = next(s for s in manifest(2) if s["split"]=="eval" and s["seed"]==600002)
        layout = build(dict(spec,radio=dict(wall_db=38)))
        sites = list(layout.grid.sites)
        scores = compare(layout)
        self.assertEqual(layout.grid.sites, sites)
        for panel in "BC":
            row = scores[panel]
            self.assertEqual(row["reserved"]["viable"],0)
            self.assertEqual(row["shared"]["viable"],1)
            self.assertGreaterEqual(row["free"]["viable"],1)
            self.assertEqual(row["shared"]["xy"],(7.378,-6.25))
            for metric in row.values():
                self.assertEqual(metric["bottleneck_dbm"],min(metric["sr_dbm"],metric["rb_dbm"]))
