import json
import math
import unittest
from itertools import pairwise

from relay_on_me import ROOT
from relay_on_me.dashboard.maps import initial, key
from relay_on_me.inspection02.environments import ARCHIVE, FAMILIES, SHAPES, build, generate, manifest
from relay_on_me.inspection02.environments_v2 import expand, panel_box
from relay_on_me.inspection02.mission import RelayFollower
from relay_on_me.radio import crosses


def warehouse(shape="u", seed=7, **options):
    return generate("warehouse",seed,version=2,shape=shape,**options)


class PlanarMapsTest(unittest.TestCase):
    def test_splits_and_clearance(self):
        rows = manifest(2)
        self.assertEqual(len({m["seed"] for m in rows+manifest()}),320)
        self.assertEqual({m["shape"] for m in rows if m["split"]=="ood"},{"rooms","irregular"})
        for row in rows:
            with self.subTest(row=row):
                self.assertEqual(row["shape"] in ("rooms","irregular"),row["split"]=="ood")
                layout = build(row)
                self.assertEqual(layout.spec["shape"],row["shape"])
                for p in layout.spawns.values():
                    self.assertEqual(layout.channel.link(p[:2],layout.base)["walls"],0)
                walls = expand([*layout.walls.values(),(*layout.base,.38,.42),
                                *map(panel_box,layout.panels.values())])
                start = layout.spawns["Scout"][:2]
                for name,route in layout.routes.items():
                    self.assertEqual(route[0],start)
                    self.assertEqual(route[-1],layout.panels[name])
                    start = route[-2]
                self.assertEqual(layout.home[0],start)
                self.assertEqual(layout.home[-1],layout.spawns["Scout"][:2])
                for path in [*layout.routes.values(),layout.home]:
                    for a,b in pairwise(path):
                        self.assertTrue(layout.inside(a) and layout.inside(b))
                        self.assertFalse(any(crosses(a,b,w) for w in walls))
                p = layout.spawns["Relay"][:2]
                for q in layout.probes+[layout.fixed_xy]:
                    path = layout.grid.path(p,q)
                    self.assertEqual((path[0],path[-1]),(p,q))
                    for a,b in pairwise(path):
                        self.assertTrue(layout.inside(a) and layout.inside(b))
                        self.assertTrue(layout.grid.clear(a,b))
                    p = q

    def test_reproducibility_and_edits(self):
        for family in FAMILIES:
            for shape in SHAPES:
                with self.subTest(family=family,shape=shape):
                    layout = generate(family,7,version=2,shape=shape)
                    spec = json.loads(json.dumps(layout.spec))
                    self.assertEqual(build(spec).geometry(),layout.geometry())
                    self.assertEqual(key(spec),key(build(spec).spec))
                    other = generate(family,7,version=2,shape=shape,radio={"seed":99})
                    self.assertEqual(layout.spec,dict(other.spec,radio=spec["radio"]))
                    self.assertEqual(layout.deploy,other.deploy)
        self.assertNotEqual(warehouse().spawns,warehouse(seed=8).spawns)
        self.assertNotEqual(warehouse().base,warehouse(seed=8).base)
        spec = warehouse().spec
        self.assertEqual(build(dict(spec,obstacles=[])).spec["obstacles"],[])
        reserved = manifest(2)[0]
        self.assertEqual(build(reserved).spec,build(dict(reserved,shape="u",width=16,obstacles=[])).spec)
        with self.assertRaises(ValueError):
            build(dict(reserved,version=1))

    def test_invalid_layouts(self):
        spec = warehouse().spec
        for changes in (dict(shape="invalid"),dict(shape="square"),dict(width=20),
                        dict(obstacles=[[5,0,.4,.4,1]]),dict(base=[5,0]),
                        dict(obstacles=[[5,0,10,.4,1]]),
                        dict(spawns=dict(spec["spawns"],Scout=spec["spawns"]["Relay"])),
                        dict(spawns=dict(spec["spawns"],Relay=[5,0,1])),
                        dict(base=spec["spawns"]["Scout"][:2])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                build(dict(spec,**changes))

    def test_preview_and_calibration(self):
        layout = warehouse()
        preview = layout.preview()
        self.assertIsNone(preview["heat"]["grid"][-32])
        self.assertEqual(initial(layout)["fixed"]["relay"][:2],layout.deploy[-1])
        self.assertEqual(initial(layout)["start"]["scout"],layout.spawns["Scout"])
        self.assertEqual(preview["fixed_xy"],layout.fixed_xy)
        self.assertEqual(preview["relay_coverage"]["A"]["total"],len(layout.grid.sites))
        self.assertEqual(preview["relay_coverage"]["B"]["viable"],0)
        self.assertGreater(warehouse(radio={"wall_db":0}).coverage["B"]["viable"],0)
        self.assertGreaterEqual(layout.channel.link((0,0),(10,0))["walls"],2)
        layout2 = warehouse("square",width=14)
        self.assertEqual(layout2.spec["depth"],14)

    def test_beacons_gate_probe(self):
        layout = warehouse()
        relay = layout.spawns["Relay"]
        follower = RelayFollower(layout,True)
        for _ in range(4):
            self.assertEqual(follower.command(relay,[False,True]),(0,0))
        follower.command(relay,[False,True])
        self.assertNotEqual(follower.command(relay,[False,True]),(0,0))
        for _ in range(4):
            command = follower.command(relay,[True,True])
        self.assertEqual(command,(0,0))

    @unittest.skipUnless(ARCHIVE.is_file() or (ROOT/".dist"/"scene.zip").is_file(), "Local export required")
    def test_manual_reset(self):
        from relay_on_me.inspection02.control import LocalControl
        layout = warehouse("rooms")
        control = LocalControl(layout)
        self.addCleanup(control.close)
        self.assertFalse(control.step("Relay","left")["collision"])
        state = control.reset()
        for role,pose in layout.spawns.items():
            self.assertLess(math.dist(state[role.lower()],pose),.01)

