import unittest
from types import SimpleNamespace
from unittest.mock import patch

from relay_on_me.diagnostics.radio_crossing import CrossingTrace
from relay_on_me.diagnostics.radio_trace import RadioTrace


class CrossingTest(unittest.TestCase):
    @patch.object(RadioTrace, "_tick")
    def test_only_switch_after_scout_clears_the_shared_site(self, tick):
        env = CrossingTrace.__new__(CrossingTrace)
        env.first = env.goal = (0.,0.)
        env.target = (2.,0.)
        env.release = env.arrival = None
        env.shared = object()
        env.nav = {"Relay":SimpleNamespace(network=None)}
        env.cross = True
        env.poses = {"Scout":(2.8,0.,0.),"Relay":(0.,0.,0.)}
        env.tick = 20
        commands = {}
        env._tick(commands)
        self.assertIsNone(env.release)
        self.assertEqual(commands["Relay"][1],env.first)
        env.poses["Scout"] = (3.,0.,0.)
        env.cross = False
        env._tick(commands)
        self.assertIsNone(env.release)
        env.cross = True
        env._tick(commands)
        self.assertEqual(env.release,2.)
        self.assertIs(env.nav["Relay"].network,env.shared)
        self.assertEqual(commands["Relay"][1],env.target)
        env.tick = 80
        env.poses["Relay"] = (2.01,0.,0.)
        env._tick(commands)
        self.assertEqual((env.release,env.arrival),(2.,8.))
