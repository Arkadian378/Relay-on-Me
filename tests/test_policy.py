import math
import unittest

import numpy as np

from relay_on_me.inspection02.environments import generate, SHAPES
from relay_on_me.inspection02.peer import Inbox, LocalState, PeerNetwork
from relay_on_me.inspection02.policy import scout_decision, relay_decision, critic_state
from relay_on_me.inspection02.rewards import MissionRewards


class PolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = generate("warehouse", 7, version=2, shape="u")
        cls.scout = LocalState(cls.layout.spawns["Scout"], "approach",
                               mission_progress="B · 1/3 captured", last_base_ack_seq=1)
        cls.relay = LocalState(cls.layout.spawns["Relay"], "hold", base_dbm=-60)
        cls.empty = Inbox("Scout").read(0)

    def test_sizes_and_decoding_across_floor_plans(self):
        for shape in SHAPES:
            layout = generate("warehouse", 7, version=2, shape=shape)
            a, b = [LocalState(layout.spawns[r], "hold") for r in ("Scout", "Relay")]
            s = scout_decision(layout, 0, a, self.empty, [], [])
            r = relay_decision(layout, 0, b, self.empty)
            self.assertEqual(s.decode(1), ("advance", layout.panels["A"]))
            self.assertEqual(r.targets[3], layout.fixed_xy)
            for decision, size, n in ((s, 43, 4), (r, 58, 7)):
                self.assertEqual(decision.observation.shape, (size,))
                self.assertEqual(decision.observation.dtype, np.float32)
                self.assertEqual(decision.mask.shape, (n,))
                self.assertEqual(decision.mask.dtype, np.bool_)
                self.assertEqual(decision.decode(0), ("hold", None))
                for i in [-1, n, *np.flatnonzero(~decision.mask)]:
                    with self.assertRaises(ValueError):
                        decision.decode(i)
            for i in np.flatnonzero(r.mask)[1:]:
                self.assertIn(r.decode(i)[1], layout.grid.sites)
            links = {k: {"p": .7} for k in ("sr", "rb", "sb")}
            state = critic_state(s, r, links)
            self.assertEqual(state.shape, (115,))
            links["sr"]["p"] = 0
            changed = critic_state(s, r, links)
            np.testing.assert_array_equal(state[:-3], changed[:-3])
            self.assertNotEqual(state[-3], changed[-3])

    def test_peer_goals_expire_and_mask_payload(self):
        network = PeerNetwork(7, 10, delay_ticks=(1, 1))
        link = dict(p=1, dbm=-50)
        for tick in range(2):
            views = network.advance(tick, link, self.scout, self.relay)
        view = views["Relay"]
        fresh = relay_decision(self.layout, .1, self.relay, view)
        self.assertTrue(fresh.mask[2])
        self.assertIn(fresh.targets[2], self.layout.grid.sites)
        self.assertEqual(fresh.observation[34:37].tolist(), [0, 1, 0])
        stale = network.inboxes["Relay"].read(1.7)
        r = relay_decision(self.layout, 1.7, self.relay, stale)
        self.assertFalse(r.mask[2])
        self.assertIsNone(r.targets[2])
        leaked = dict(view, age_s=1.6)
        masked = relay_decision(self.layout, 1.7, self.relay, leaked)
        np.testing.assert_array_equal(r.observation, masked.observation)
        self.assertEqual(r.targets, masked.targets)
        np.testing.assert_array_equal(r.mask, masked.mask)

    def test_scout_progress_and_invalid_pose(self):
        def decision(own, captured="", confirmed=""):
            return scout_decision(self.layout, 12, own, self.empty, captured, confirmed)
        parked = LocalState((*self.layout.panels["A"], -math.pi/2), "hold")
        self.assertEqual(decision(parked).mask.tolist(), [True, False, True, False])
        after = decision(parked, "A")
        self.assertEqual(after.mask.tolist(), [True, True, False, True])
        self.assertEqual(after.decode(1)[1], self.layout.panels["B"])
        self.assertFalse(decision(parked, "A", "A").mask[3])
        self.assertEqual(decision(parked, "ABC", "A").mask.tolist(), [True, False, False, True])
        with self.assertRaises(ValueError):
            decision(parked, "B")
        invalid = LocalState((float("nan"), 0, 0), "hold")
        for d in (decision(invalid), relay_decision(self.layout, 0, invalid, self.empty)):
            self.assertEqual(d.mask.sum(), 1)
            self.assertTrue(d.mask[0])


class RewardTest(unittest.TestCase):
    distance = {"Scout": 0, "Relay": 0}

    def test_ack_once_and_partition_invariance(self):
        score = MissionRewards()
        events = {"A": dict(capture=.2, sha256="a")}
        first = score.advance(1, events, dict(Scout=1, Relay=0))
        self.assertAlmostEqual(first.scout, first.team + 1.98)
        events["A"].update(confirmed=1.3, ack_at_panel=True)
        travel = dict(Scout=1, Relay=2)
        second = score.advance(2, events, travel)
        self.assertAlmostEqual(second.relay, second.team - .04)
        third = score.advance(3, events, travel)
        self.assertAlmostEqual(third.team, -.1)
        single = MissionRewards().advance(3, events, travel)
        self.assertAlmostEqual(single.team, 40 - .3 - 1.1 * .05)
        for key in ("team", "scout", "relay"):
            self.assertAlmostEqual(sum(getattr(r, key) for r in (first, second, third)),
                                   getattr(single, key))

    def test_terminal_precedence_and_distinct_files(self):
        events = {p: dict(capture=10, confirmed=180, ack_at_panel=False, sha256=p) for p in "ABC"}
        for collision, expected in ((True, "collision"), (False, "success")):
            score = MissionRewards()
            result = score.advance(180, events, self.distance, collision=collision)
            self.assertEqual(result.outcome, expected)
            with self.assertRaises(RuntimeError):
                score.advance(180, events, self.distance)
        events["C"]["sha256"] = "B"
        with self.assertRaises(ValueError):
            MissionRewards().advance(180, events, self.distance)
        partial = MissionRewards().advance(180, {"A": events["A"]}, self.distance)
        self.assertEqual(partial.outcome, "timeout")
        self.assertLess(partial.team, 0)
