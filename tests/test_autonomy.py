import math
import unittest
from unittest.mock import Mock

from relay_on_me.inspection02.autonomy import FeedbackMission, catalog_drive
from relay_on_me.inspection02.demo import START
from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.warehouse import ARCHIVE


class CatalogTests(unittest.TestCase):
    def test_signed_commands_and_bounds(self):
        self.assertEqual(catalog_drive(.2, .02), ("move_forward", .2, 0))
        self.assertEqual(catalog_drive(-.3, 0), ("move_backward", -.3, 0))
        self.assertEqual(catalog_drive(0, -.3), ("turn_right", 0, -.75))
        self.assertEqual(catalog_drive(0, .3), ("turn_left", 0, .75))
        self.assertEqual(catalog_drive(0, 0), ("stop", 0, 0))
        for pair in [(math.nan, 0), (0, math.inf), (-.47, 0)]:
            with self.assertRaises(ValueError):
                catalog_drive(*pair)


@unittest.skipUnless(ARCHIVE.exists(), "Missing local Inspection 02 archive")
class FeedbackTests(unittest.TestCase):
    def setUp(self):
        actor = Mock()
        actor.act.return_value = ({0: {"Scout": 1, "Relay": 0}}, None)
        self.env = FeedbackMission(actor, Mock(return_value=b"frame"))
        self.addCleanup(self.env.close)
        self.poses = {r: (*xy, 0.) for r, xy in START.items()}

    def test_observed_heading_and_decision_rate(self):
        self.poses["Scout"] = (*START["Scout"], 1.)
        self.env.start(self.poses)
        for i in range(11):
            drives = self.env.drive()
            self.assertEqual(drives["Scout"][0], "turn_right")
            self.assertEqual(drives["Relay"][0], "stop")
            self.env.feedback(self.poses)
        self.assertEqual(self.env.actor.act.call_count, 2)
        self.assertEqual(self.env.distance["Scout"], 0)

    def test_block_wrong_scene_and_discontinuity(self):
        with self.assertRaises(ValueError):
            self.env.start(self.poses | {"Scout": (1., 0., 0.)})
        self.env.start(self.poses)
        for xy in [(0, .75), (0, -2.), (.5, -.75)]:
            with self.assertRaises(RuntimeError):
                self.env.feedback(self.poses | {"Scout": (*xy, 0.)})

    def test_editor_spawn_and_radio(self):
        layout = build(dict(version=2, family="industrial", shape="l", seed=7,
                            radio=dict(seed=123)))
        with FeedbackMission(self.env.actor, self.env.photo, layout) as mission:
            with self.assertRaises(ValueError):
                mission.start(self.poses)
            mission.start(layout.spawns)
            self.assertEqual(mission.seed, 123)
            self.assertEqual(mission.poses, layout.spawns)
            self.assertEqual(set(mission.drive()), set(START))

    def test_external_camera_only_at_panel(self):
        self.env.start(self.poses)
        self.env._capture()
        self.env.photo.assert_not_called()
        self.env.poses["Scout"] = (*self.env.layout.panels["A"], 0.)
        self.env._capture()
        self.assertEqual(self.env.photos, {"A": b"frame"})
        self.env.poses["Scout"] = (*self.env.layout.panels["B"], 0.)
        with self.assertRaises(RuntimeError):
            self.env._capture()
