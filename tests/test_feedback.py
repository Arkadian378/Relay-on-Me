"""Exercise the position watchdog without connecting to a broker."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from relay_on_me.dashboard.feedback import LiveMonitor, PositionGuard, latest_recording
from relay_on_me.diagnostics.playground import prepare


class FeedbackTest(unittest.TestCase):
    def setUp(self):
        self.guard = PositionGuard()
        self.msg = dict(source_type="sim", timestamp_ms=2300, position=dict(x=1, y=2, z=3))

    def test_both_positions_required_and_threshold_is_exclusive(self):
        gate = self.guard.guard
        self.assertEqual(gate("left", 0), "stop")
        self.assertTrue(self.guard.receive("Scout", self.msg, False, 0))
        self.assertEqual(gate("left", 0), "stop")
        self.assertTrue(self.guard.receive("Relay", self.msg, False, .1))
        self.assertEqual(gate("left", .05), "stop")
        self.assertEqual(gate("left", .299), "left")
        self.assertEqual(gate("left", .3), "stop")
        self.assertTrue(self.guard.receive("Scout", dict(self.msg, timestamp_ms=2301), False, .31))
        self.assertEqual(gate("left", .32), "left")
        self.assertEqual(gate("left", .32, connected=False), "stop")

    def test_invalid_or_repeated_messages_do_not_refresh(self):
        self.guard.receive("Scout", self.msg, False, 0)
        self.assertFalse(self.guard.receive("Scout", dict(self.msg, timestamp_ms=2301), True, .2))
        for change in (dict(timestamp_ms=2300), dict(timestamp_ms=2222), dict(timestamp_ms=None),
                       dict(timestamp_ms=float("nan")), dict(source_type="edit"),
                       dict(position=dict(x=1)), dict(position=dict(x=0, y=0, z=float("inf")))):
            self.assertFalse(self.guard.receive("Scout", {**self.msg, "timestamp_ms":2400, **change},
                                                False, .2))
        state = self.guard.sample(.33)["poses"]["Scout"]
        self.assertEqual((state["count"], state["age_ms"], state["state"]), (1, 330, "stale"))

    def test_replay_never_uses_future_or_merged_positions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()/"cloud-20261220T000000Z"
            folder.mkdir()
            (folder/"poses.json").write_text(json.dumps({
                "Scout/position": [[9, [0, 0, 0]], [9.5, [1, 0, 0]]],
                "Relay/position": [[9.1, [0, 1, 0]], [9.5, [0, 1, 0]]],
                "Relay/rotation": [[9.4, [0, 0, 1]]],
            }))
            log = []
            for phase, t, x in [("baseline", 0, 0), ("after Relay", 1, .2)]:
                poses = {role: dict(v0=dict(xyz=dict(x=x, y=0, z=0), updates=10),
                                    v1=dict(xyz=None)) for role in ("Scout", "Relay")}
                log.append(json.dumps(dict(phase=phase, elapsed_s=t, poses=poses)))
            (folder/"motion.jsonl").write_text("\n".join(log))
            data = latest_recording(folder.parent)
        f = data["frames"]
        self.assertEqual(f[0]["poses"]["Relay"]["state"], "missing")
        self.assertFalse(f[2]["stop"])
        self.assertTrue(f[8]["stop"])
        self.assertEqual(f[8]["poses"]["Scout"]["xyz"][0], 0)
        self.assertFalse(f[-1]["stop"])
        self.assertEqual(f[-1]["poses"]["Relay"]["offset_m"], 0)
        self.assertEqual(data["snapshots"][-1]["Relay"]["delta_m"], .2)

    @patch("relay_on_me.dashboard.feedback.time.monotonic", return_value=15)
    def test_mqtt_scope_disconnect_and_no_writes(self, _clock):
        mqtt = Mock(connected=True, topic_prefix="test/")
        client = SimpleNamespace(mqtt=mqtt, config=SimpleNamespace(
            mqtt_use_tls=True, runtime_mode="simulation"))
        pair = {k: SimpleNamespace(uuid=k.lower()) for k in ("Scout", "Relay")}
        monitor = LiveMonitor(client, pair)
        self.assertEqual(mqtt.subscribe.call_count, 2)
        for call, name in zip(mqtt.subscribe.call_args_list, pair):
            topic, callback = call.args
            self.assertEqual(topic, f"test/cyberwave/twin/{name.lower()}/position")
            callback(self.msg, SimpleNamespace(topic=topic.replace("position", "rotation"), retain=False))
            self.assertEqual(monitor.sample()["poses"][name]["state"], "missing")
            callback(self.msg, SimpleNamespace(topic=topic, retain=False))
        self.assertFalse(monitor.sample()["stop"])
        mqtt.connected = False
        self.assertTrue(monitor.sample()["stop"])
        mqtt.publish.assert_not_called()
        with self.assertRaises(ValueError):
            prepare(client, None, None, True, passive=True)
