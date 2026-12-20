"""Offline tests for the Cyberwave Playground experiment."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from relay_on_me.diagnostics.playground import check_motion, resolve


def sample(x, count):
    xyz = {"x": x, "y": 0.0, "z": 0.05} if x is not None else None
    return {"Scout": {"v0": {"xyz": xyz, "updates": count},
                      "v1": {"xyz": None, "updates": 0}}}


class PlaygroundTest(unittest.TestCase):
    def test_existing_twin_reused(self):
        create = Mock()
        twin = SimpleNamespace(name="Scout")
        self.assertIs(resolve([twin], "Scout", create), twin)
        create.assert_not_called()
        with self.assertRaises(SystemExit):
            resolve([twin, twin], "Scout", create)

    def test_motion_requires_fresh_readings_and_correct_role(self):
        rest, baseline = sample(0, 1), sample(0, 2)
        for active, x, count, expected in [
            ("Scout", 0.2, 3, True),
            ("Scout", 0, 3, False),
            ("Relay", 0, 3, True),
            ("Relay", 0.2, 3, False),
            ("Relay", 0, 2, False),
            ("Scout", None, 3, False),
        ]:
            with self.subTest(active=active, x=x, count=count):
                passed, _ = check_motion("Scout", active, rest, baseline, baseline, sample(x, count))
                self.assertEqual(passed, expected)
