import unittest

import numpy as np

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.parallel import ParallelEnv
from relay_on_me.inspection02.warehouse import ARCHIVE


@unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
class ParallelTest(unittest.TestCase):
    def test_seeded_slots_match_serial_and_reset_independently(self):
        layout = generate("warehouse", 7, version=2, shape="u")
        with ParallelEnv([layout.spec] * 2) as pool, MultiAgentEnv(layout) as serial:
            batch = pool.reset({0: 7, 1: 19})
            serial.reset(seed=7)
            self.assertNotEqual(batch[0][1]["seed"], batch[1][1]["seed"])
            np.testing.assert_array_equal(serial.state(), pool.states[0])
            self.assertFalse(np.array_equal(pool.states[0], pool.states[1]))
            move = dict(Scout=1, Relay=3)
            with self.assertRaises(ValueError):
                pool.step({0: move, 1: dict(Scout=2, Relay=0)})
            for _ in range(3):
                results = pool.step({0: move, 1: dict(Scout=0, Relay=0)})
                single = serial.step(move)
                self.assertEqual(single[1:], results[0][1:])
                np.testing.assert_array_equal(serial.state(), pool.states[0])
            old = pool.states[0].copy()
            pool.reset({1: 7})
            np.testing.assert_array_equal(old, pool.states[0])
            self.assertEqual(pool.step({1: move})[1][-1]["elapsed_s"], 1.)
            other = generate("office", 8, version=2, shape="l")
            pool.reset({1: 19}, specs={1: other.spec})
            with MultiAgentEnv(other) as changed:
                changed.reset(seed=19)
                np.testing.assert_array_equal(changed.state(), pool.states[1])
            np.testing.assert_array_equal(old, pool.states[0])
        self.assertFalse(pool.workers)
        with self.assertRaises(RuntimeError):
            pool.reset()
