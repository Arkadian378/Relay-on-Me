import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from relay_on_me.diagnostics.pose_probe import Probe, listen


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.probe = Probe()
        self.pos = {"source_type": "sim", "position": {"x": 0, "y": 2, "z": 0}}

    def test_command_edits_retained_and_rotation_are_not_positions(self):
        for src in ("sim_tele", "edit", "edge", None):
            self.probe.record("Scout", "position", dict(self.pos, source_type=src), 0)
        for topic in ("command", "rotation", "joint", "environment"):
            self.probe.record("Scout", topic, self.pos, 0)
        self.probe.record("Scout", "position", self.pos, 0, retained=True)
        report = self.probe.summary()
        self.assertEqual(report["sim_positions"], {})
        self.assertEqual(sum(report["mqtt"].values()), 9)

    def test_malformed_feedback_does_not_create_origin(self):
        for coords in ({"x": 0}, {"x": 0, "y": 2, "z": float("nan")}):
            self.probe.record("Relay", "position", dict(self.pos, position=coords), 1)
        self.probe.record("Relay", "pose", dict(self.pos, pose_xyzw=[0] * 7), 2)
        self.assertEqual(self.probe.summary()["sim_positions"], {})

    def test_repeated_or_older_time_does_not_inflate_rate(self):
        for i, t in enumerate((1, 1, 0.9, 2)):
            self.probe.record("Scout", "position", dict(self.pos, timestamp=t), i)
        report = self.probe.summary()
        self.assertEqual(report["mqtt"]["Scout/position sim duplicate_or_old"], 2)
        self.assertEqual(report["sim_positions"]["Scout/position"]["samples"], 2)

    def test_separate_sources_and_motion_even_when_returning(self):
        for i, x in enumerate((0, 0.2, 0)):
            self.probe.record("Scout", "position", dict(self.pos, position=dict(x=x, y=2, z=0)), i/4)
        payload = dict(source_type="sim", frame_id="environment", pose_xyzw=[1, 0, 0, 0, 0, 0, 1])
        self.probe.record("Relay", "pose", payload, 0)
        stats = self.probe.summary()["sim_positions"]
        self.assertEqual(stats["Scout/position"]["arrival_hz"], 4)
        self.assertEqual(stats["Scout/position"]["max_xy_from_first_m"], 0.2)
        self.assertEqual(stats["Relay/pose"]["first_xyz"], (1, 0, 0))
        self.assertIsNone(stats["Relay/pose"]["arrival_hz"])

    def test_derived_frames_exclude_camera(self):
        pose = dict(position=self.pos["position"], orientation=dict(x=0, y=0, z=0, w=1))
        payload = dict(
            header=dict(frame_id="environment", substrate="SUBSTRATE_SIM"),
            frames=[dict(child_frame_id=name, pose=pose, pose_provenance="POSE_PROVENANCE_GROUND_TRUTH")
                    for name in ("camera", "base_footprint")],
        )
        self.probe.record("Relay", "frame_poses", payload, 0)
        self.assertEqual(list(self.probe.summary()["sim_positions"]), ["Relay/frame_poses/base_footprint"])

    @patch("builtins.print")
    def test_scoped_listener_routes_packets_without_publishing(self, _print):
        subscriptions = {}
        mqtt = Mock(topic_prefix="test/", connected=True, disconnect_count=0)
        mqtt.subscribe.side_effect = lambda pattern, cb, **kw: subscriptions.update({pattern: cb})
        mqtt.is_subscribed.side_effect = subscriptions.__contains__
        config = SimpleNamespace(runtime_mode="simulation", mqtt_use_tls=True)
        pair = {role: SimpleNamespace(uuid=role.lower(), environment_uuid="scene")
                for role in ("Scout", "Relay")}

        def traffic(_seconds):
            root = "test/cyberwave/twin/scout/"
            callback = subscriptions[root + "#"]
            callback(self.pos, SimpleNamespace(topic=root + "position", retain=False))
            callback(self.pos, SimpleNamespace(topic=root + "position", retain=True))

        with patch("relay_on_me.diagnostics.pose_probe.time.sleep", side_effect=traffic):
            stats = listen(SimpleNamespace(mqtt=mqtt, config=config), pair, 5)
        mqtt.publish.assert_not_called()
        self.assertEqual(len(subscriptions), 5)
        self.assertFalse(stats["unconfirmed"])
        self.assertEqual(stats["sim_positions"]["Scout/position"]["samples"], 1)


if __name__ == "__main__":
    unittest.main()
