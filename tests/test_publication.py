import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from relay_on_me.inspection02.environments import build, generate
from relay_on_me.inspection02.publication import (
    PublicationError, geometry_id, publish_scene, published_pair, scene_plan,
)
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


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.layout = generate("warehouse", 7, version=2, shape="u")
        self.scenes = []
        self.twins = []
        cw = self.cw = Mock()
        cw.workspaces.list.return_value = [SimpleNamespace(uuid="workspace")]
        cw.projects.list.return_value = [SimpleNamespace(name="Relay on Me", uuid="project")]
        cw.assets.get_by_registry_id.return_value = SimpleNamespace(uuid="beast")
        cw.environments.list.return_value = self.scenes
        cw.twins.list.return_value = self.twins
        cw.environments.get.side_effect = lambda uid: self.scenes[0]
        cw.environments.export_mujoco_scene.return_value = b"export"

        def create(name, description, project_id):
            scene = SimpleNamespace(name=name, description=description, project_uuid=project_id,
                                    uuid="env", slug="team/envs/example", settings={},
                                    has_running_simulation=False)
            self.scenes.append(scene)
            return scene

        def twin(asset_id, environment_id, **params):
            self.twins.append(SimpleNamespace(uuid=str(len(self.twins)), asset_uuid=asset_id,
                                              environment_uuid=environment_id, **params))

        def bulk(uid, batch):
            self.scenes[0].settings["procedural_primitives"] = [
                p.to_dict() for p in batch.procedural_primitives]

        cw.environments.create.side_effect = create
        cw.twins.create.side_effect = twin
        self.batch = cw.api.src_app_api_environments_create_environment_procedural_primitives_bulk
        self.batch.side_effect = bulk
        check = patch("relay_on_me.inspection02.publication.verify_export")
        self.check = check.start()
        self.addCleanup(check.stop)

    def publish(self):
        return publish_scene(self.cw, self.layout, Mock())

    def test_existing_mission_target_rechecks_link_twins_and_activity(self):
        publication = dict(status="verified", **self.publish())
        space, = self.cw.workspaces.list()
        def resolve(**override):
            return published_pair(self.cw, space, self.layout, publication | override)
        self.assertEqual(set(resolve()), {"Scout", "Relay"})
        for change in (dict(url="https://cyberwave.com/other"), dict(geometry_id="changed")):
            with self.assertRaises(PublicationError):
                resolve(**change)
        self.scenes[0].has_running_simulation = True
        with self.assertRaises(PublicationError):
            resolve()
        self.scenes[0].has_running_simulation = False
        self.twins[0].position_y += .2
        with self.assertRaises(PublicationError):
            resolve()
        self.assertFalse(self.cw.environments.simulations.mock_calls)

    def test_create_reuse_and_verify_without_starting_simulation(self):
        self.assertFalse(self.publish()["reused"])
        self.assertTrue(self.publish()["reused"])
        self.cw.environments.create.assert_called_once()
        self.assertEqual(self.cw.twins.create.call_count, 2)
        self.batch.assert_called_once()
        self.assertEqual(self.check.call_count, 2)
        self.check.assert_called_with(b"export", self.layout)
        self.assertFalse(self.cw.environments.simulations.mock_calls)

    def test_retry_after_interrupted_upload(self):
        bulk = self.batch.side_effect
        self.batch.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.publish()
        self.batch.side_effect = bulk
        self.assertFalse(self.publish()["reused"])
        self.assertEqual(self.cw.twins.create.call_count, 2)
        self.cw.environments.create.assert_called_once()

    def test_refuse_unmanaged_active_or_modified_scenes(self):
        self.publish()
        scene = self.scenes[0]
        for field, value in [("description", "other"), ("has_running_simulation", True),
                             ("project_uuid", "other")]:
            with patch.object(scene, field, value), self.assertRaises(PublicationError):
                self.publish()
        self.twins[0].rotation_z += .1
        with self.assertRaises(PublicationError):
            self.publish()
        self.batch.assert_called_once()
        self.assertEqual(self.cw.twins.create.call_count, 2)
        self.cw.environments.create.assert_called_once()
