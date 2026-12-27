import unittest
from unittest.mock import Mock, patch

import numpy as np

from relay_on_me.diagnostics.state_probe import replay
from relay_on_me.inspection02.demo import Inspection02, START
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import ROLES


def samples(count):
    return [dict(t=i*.05, stop=False, poses={
        r: dict(state="fresh", age_ms=0, xyz=(*START[r], -.07)) for r in ROLES})
        for i in range(count)]


@unittest.skipUnless(ARCHIVE.exists(), "No local Inspection 02 export")
class StateProbeTest(unittest.TestCase):
    def setUp(self):
        self.env = MultiAgentEnv(Inspection02(START), state_version=3)
        self.addCleanup(self.env.close)
        self.actor = Mock()
        self.actor.act.return_value = ({0: {"Scout": 1, "Relay": 0}}, None)

    def test_stop_clears_history_even_between_policy_ticks(self):
        frames = samples(33)
        frames[0]["poses"]["Relay"] = dict(state="missing")
        frames[9]["poses"]["Scout"]["age_ms"] = 300
        frames[9]["poses"]["Scout"]["state"] = "stale"
        frames[10]["stop"] = True
        frames[-1]["t"] = 1.59
        frames[31]["poses"]["Scout"]["xyz"] = (.15, -.75, -.08)
        rows = list(replay(self.env, self.actor, frames))
        self.assertEqual([r["status"] for r in rows],
                         ["stop", "proposal", "stop", "stop", "proposal", "proposal"])
        self.assertEqual([r["segment_s"] for r in rows if "goals" in r], [0., 0., 1.])
        self.assertEqual(rows[-1]["poses"]["Scout"], (.15, -.75, 0.))
        self.assertEqual(self.actor.act.call_count, 3)
        self.assertFalse(self.env.active)
        self.assertEqual(self.env.data.time, 0)
        self.assertFalse(self.env.data.ctrl.any())

    def test_probe_inputs_match_reference_on_identical_poses(self):
        frames = samples(1)
        frames[0]["poses"]["Scout"]["xyz"] = (.15, -.75, -.08)
        poses = [(*frames[0]["poses"][r]["xyz"][:2], 0.) for r in ROLES]
        with patch("relay_on_me.inspection02.multiagent.pose", side_effect=poses):
            expected, _ = self.env.reset()
        with self.assertRaises(ValueError):
            list(replay(self.env, self.actor, frames))
        self.env.close()
        rows = list(replay(self.env, self.actor, frames))
        actual = self.actor.act.call_args.args[0][0]
        for role, action in (("Scout", 1), ("Relay", 0)):
            self.assertEqual(rows[0]["goals"][role], expected[role].decode(action))
            np.testing.assert_array_equal(actual[role].mask, expected[role].mask)
            np.testing.assert_array_equal(actual[role].observation, expected[role].observation)
