import math
import unittest

from relay_on_me.inspection02.environments import build, generate
from relay_on_me.inspection02.publication import geometry_id, scene_plan
from relay_on_me.inspection02.sync import verify_export
from relay_on_me.inspection02.warehouse import ARCHIVE


class ScenePlanTest(unittest.TestCase):
    def test_boxes_and_spawn_quaternions(self):
        for layout in (generate("warehouse", 7),
                       generate("warehouse", 7, version=2, shape="u"),
                       generate("office", 7, version=2, shape="rooms")):
            twins, parts = scene_plan(layout)
            self.assertEqual(len(parts), len(layout.boxes))
            for primitive, (name, xyz, size, color) in zip(parts, layout.boxes):
                self.assertEqual(primitive.name, name)
                self.assertTrue(primitive.fixed_base)
                self.assertEqual(primitive.position.to_dict(), list(xyz))
                self.assertEqual(primitive.parameters, dict(width=size[0], depth=size[1],
                                                            height=size[2], color=color))
            for role, (x, y, yaw) in layout.spawns.items():
                t = twins[role]
                self.assertEqual((t["position_x"], t["position_y"]), (x, y))
                self.assertAlmostEqual(2*math.atan2(t["rotation_z"], t["rotation_w"]), yaw)

    def test_radio_changes_reuse_geometry_but_rotation_does_not(self):
        layout = generate("warehouse", 7, version=2, shape="u")
        spec = dict(layout.spec, radio=dict(seed=19, wall_db=12))
        self.assertEqual(geometry_id(layout), geometry_id(build(spec)))
        spec["spawns"] = dict(spec["spawns"], Scout=[*layout.spawns["Scout"][:2], 0])
        self.assertNotEqual(geometry_id(layout), geometry_id(build(spec)))

    @unittest.skipUnless(ARCHIVE.is_file(), "No local export")
    def test_legacy_export_and_mismatched_map(self):
        data = ARCHIVE.read_bytes()
        verify_export(data)
        with self.assertRaises(ValueError):
            verify_export(data, generate("warehouse", 7, version=2, shape="u"))
