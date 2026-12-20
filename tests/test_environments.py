import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from relay_on_me import ROOT
from relay_on_me.dashboard.maps import MapLibrary, key
from relay_on_me.inspection02.environments import (
    ARCHIVE, FAMILIES, SPLITS, build, generate, manifest,
)
from relay_on_me.radio import Channel


class EnvironmentTest(unittest.TestCase):
    def test_splits_and_routes(self):
        rows = manifest()
        self.assertEqual(len({m["seed"] for m in rows}), 160)
        self.assertEqual(Counter((m["family"], m["split"]) for m in rows),
                         {(f, s): n for f in FAMILIES for s, n in SPLITS.items()})
        for row in rows:
            layout = build(row)
            self.assertEqual(layout.spec["width"] > 12.5, row["split"] == "ood")
            for panel, point in layout.panels.items():
                self.assertEqual(layout.routes[panel][0], (point[0], -.75))
                self.assertEqual(layout.routes[panel][-1], point)

    def test_reproducibility(self):
        for family in FAMILIES:
            spec = generate(family, 7).spec
            self.assertEqual(build(json.loads(json.dumps(spec))).spec, spec)
            self.assertEqual(key(spec), key(build(spec).spec))
            self.assertNotEqual(spec["panels"], generate(family, 8).spec["panels"])
            other = generate(family, 7, radio={"seed": 42})
            self.assertEqual(spec["obstacles"], other.spec["obstacles"])
            self.assertEqual(spec["panels"], other.spec["panels"])
            self.assertTrue(generate(family, 0, width=10, depth=6.4, density=5).routes)

    def test_reserved_and_custom(self):
        item = manifest()[0]
        self.assertEqual(build(item).spec, build(dict(item, obstacles=[], width=14)).spec)
        with self.assertRaises(ValueError):
            build(dict(item, split="test"))
        spec = generate("warehouse", 1).spec
        self.assertEqual(build(dict(spec, obstacles=[])).spec["obstacles"], [])
        for change in (dict(obstacles=spec["obstacles"]*2), dict(seed=-1), dict(width=16),
                       dict(base=[0, 0]), dict(radio={"loss": 1.1}), dict(depth=float("nan")),
                       dict(obstacles=[[2, -.8, .2, .5, 1]]),
                       dict(obstacles=[[4, -1.6, 9.5, .2, 1.5]])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                build(dict(spec, **change))

    def test_heat(self):
        layout = generate("office", 13)
        preview = layout.preview()
        heat = preview["heat"]
        self.assertEqual(len(heat["grid"]), heat["nx"] * heat["ny"])
        x, y, right, top = layout.bounds
        point = x+(right-x)/2/heat["nx"], y+(top-y)/2/heat["ny"]
        relay = preview["fixed_x"], .75
        db = lambda a, b: layout.channel.link(a, b)["dbm"]
        self.assertEqual(heat["grid"][0], [round(db(point, layout.base), 1),
                         round(min(db(point, relay), db(relay, layout.base)), 1)])
        self.assertLess(Channel(((0, 0, .1, .2),)*40, wall_db=100).link((-1, 0), (1, 0))["p"], 1e-100)

    def test_favorites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"runs"
            lib = MapLibrary(root)
            item = {"name": "Dock", "spec": {"family": "industrial", "seed": 7}}
            saved = lib.action("save", item)
            self.assertEqual(saved, MapLibrary(root).saved())
            with self.assertRaises(ValueError):
                lib.action("save", dict(item, spec=dict(item["spec"], seed=8)))
            self.assertFalse(lib.action("remove", {"id": next(iter(saved))}))
            with self.assertRaises(ValueError):
                lib.start(dict(maps=[item["spec"]]*2, methods=["fixed"], depart=False))

    @unittest.skipUnless(ARCHIVE.is_file() or (ROOT/".dist"/"scene.zip").is_file(), "Local export required")
    def test_local_batch(self):
        from relay_on_me.inspection02.control import LocalControl
        from relay_on_me.dashboard.__main__ import recordings
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"runs"
            lib = MapLibrary(root)
            spec = generate("open_field", 7).spec
            lib.start(dict(maps=[spec], methods=["direct", "return"], depart=True))
            control = LocalControl(build(spec))
            try:
                self.assertFalse(control.step("Scout", "left")["collision"])
                self.assertEqual(control.frame("Relay")[:2], b"\xff\xd8")
            finally:
                control.close()
                lib.thread.join(60)
            job = MapLibrary(root).status()
            self.assertEqual(job["status"], "complete")
            self.assertEqual(job["total"], 1)
            row, = job["rows"]
            self.assertEqual(MapLibrary(root).origins()[row["replay"]],
                             {"kind": "benchmark", "job": job["id"]})
            self.assertEqual(row["outcome"], "success")
            self.assertEqual(row["acks"], 3)
            self.assertEqual(recordings(root)[row["replay"]][0]["environment"]["spec"], spec)

