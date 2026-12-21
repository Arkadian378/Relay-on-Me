import math
import unittest

import numpy as np

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.mission import Coverage, DEADLINE
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.local_motion import HZ, ROLES


def warehouse(**radio):
    return generate("warehouse", 7, version=2, shape="u", radio=radio)


HOLD = {"Scout": 0, "Relay": 0}


class CoverageTest(unittest.TestCase):
    def test_threshold_route_and_consecutive_intervals(self):
        direct, relay = Coverage(False, -72), Coverage(True, -72)
        self.assertIsNone(direct.summary()["above_threshold_fraction"])
        for sb, sr, rb in [(-73,-72,-72), (-72,-73,-73), (-73,-72,-74), (-72,-72,-72)]:
            for tracker in (direct, relay):
                tracker.advance(dict(sb=dict(dbm=sb), sr=dict(dbm=sr), rb=dict(dbm=rb)))
        self.assertEqual(relay.summary(), dict(below_threshold_s=2/HZ,
                         longest_below_threshold_s=2/HZ, above_threshold_fraction=.5))
        self.assertEqual(direct.summary()["longest_below_threshold_s"], 1/HZ)


@unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
class MultiAgentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = MultiAgentEnv(warehouse())
        cls.addClassCleanup(cls.env.close)

    def test_synchronous_controls_and_seeded_reset(self):
        env = self.env
        def replay():
            obs, info = env.reset(seed=19)
            self.assertEqual(env.coverage.count, 0)
            self.assertEqual(info["elapsed_s"], 0)
            self.assertEqual(env.events, {})
            self.assertFalse(any(v["valid"] for v in env.inboxes.values()))
            self.assertFalse(obs["Relay"].mask[2])
            self.assertTrue(obs["Relay"].mask[3])
            for _ in range(5):
                obs, rewards, done, truncated, info = env.step(dict(Scout=1, Relay=3))
                self.assertFalse(done or truncated)
                self.assertFalse(env.data.ctrl.any())
            self.assertEqual(env.peers.tick, 5 * HZ)
            self.assertEqual(env.coverage.count, env.tick)
            self.assertEqual(info["elapsed_s"], 5)
            self.assertEqual(set(rewards), set(ROLES))
            self.assertEqual(env.state().shape, (115,))
            self.assertTrue(all(d > .01 for d in env.distance.values()))
            return env.state(), info, rewards, env.peers.summary()
        a = replay()
        b = replay()
        np.testing.assert_array_equal(a[0], b[0])
        self.assertEqual(a[1:], b[1:])
        env.reset(seed=20)
        p = env.state()[-3:].copy()
        env.reset(seed=19)
        self.assertFalse(np.array_equal(p, env.state()[-3:]))

    def test_invalid_action_is_atomic(self):
        env = self.env
        env.reset()
        before = env.state()
        for action in ({"Scout": 1}, dict(Scout=2, Relay=0), dict(Scout=1, Relay=2),
                       dict(Scout=1, Relay=-1), dict(Scout=True, Relay=0), dict(Scout=0, Relay=7)):
            with self.assertRaises(ValueError):
                env.step(action)
            np.testing.assert_array_equal(before, env.state())
            self.assertEqual(env.tick, 0)

    def test_vision_reset_images_and_privileged_pose(self):
        with MultiAgentEnv(warehouse(), mode="vision") as env:
            with self.assertRaises(RuntimeError):
                env.step(HOLD)
            obs, _ = env.reset()
            self.assertFalse(np.array_equal(obs["Scout"].rgb, obs["Relay"].rgb))
            for _ in range(4):
                moved, *_ = env.step(dict(Scout=1, Relay=0))
            self.assertFalse(np.array_equal(moved["Scout"].rgb, obs["Scout"].rgb))
            self.assertFalse(np.array_equal(moved["Scout"].observation[2:6], env.state()[2:6]))
            self.assertEqual(env.local["Scout"].pose_xy_yaw, env.sensors["Scout"].odometry.estimate)
            again, _ = env.reset()
            for role in ROLES:
                np.testing.assert_array_equal(obs[role].rgb, again[role].rgb)
                np.testing.assert_array_equal(obs[role].observation, again[role].observation)
        self.assertIsNone(env.renderer)

    def test_blackout_retarget_and_timeout(self):
        with MultiAgentEnv(warehouse(loss=1)) as env:
            obs, _ = env.reset()
            for _ in range(40):
                if obs["Scout"].mask[2]:
                    break
                obs, *_ = env.step(dict(Scout=1, Relay=0))
            obs, *_ = env.step(dict(Scout=2, Relay=0))
            self.assertTrue(obs["Scout"].mask[3])
            for action in [1] * 6 + [3] * 4 + [1] * 4:
                obs, *_ = env.step(dict(Scout=action, Relay=0))
                self.assertFalse(obs["Relay"].mask[2])
                self.assertEqual(env.nav["Scout"].goal, obs["Scout"].targets[action])
            while env.active:
                obs, rewards, done, truncated, info = env.step(HOLD)
            self.assertTrue(done)
            self.assertFalse(truncated)
            self.assertEqual(info["elapsed_s"], DEADLINE)
            self.assertEqual(info["outcome"], "timeout")
            self.assertLess(rewards["Scout"], -50)
            self.assertGreater(env.transfers["A"].drops, 0)
            self.assertFalse(env.score.acks)
            env.reset()
            self.assertFalse(env.transfers or env.photos or env.events)

    def test_vision_rendering_preserves_the_inspection_payload(self):
        photos = []
        for mode in ("state", "vision"):
            with MultiAgentEnv(warehouse(), mode) as env:
                obs, _ = env.reset()
                for _ in range(40):
                    if obs["Scout"].mask[2]:
                        break
                    obs, *_ = env.step(dict(Scout=1, Relay=3 if obs["Relay"].mask[3] else 0))
                env.step(dict(Scout=2, Relay=0))
                photos.append(env.photos["A"])
        self.assertTrue(photos[0] == photos[1], "Different JPEG payloads at the same inspection")

    def test_collision_stops_early(self):
        env = self.env
        env.reset()
        # Force a rover overlap to exercise physical contact handling.
        xy = env.poses["Relay"][:2]
        env.data.joint(env.prefixes["Scout"] + "spawn").qpos[:2] = (xy[0] + .15, xy[1])
        _, _, done, _, info = env.step(HOLD)
        self.assertTrue(done)
        self.assertEqual(info["outcome"], "collision")
        self.assertLess(info["elapsed_s"], 1.)
        self.assertFalse(env.data.ctrl.any())
        with self.assertRaises(RuntimeError):
            env.step(HOLD)

    def test_relay_switches_goal_then_loses_peer(self):
        with MultiAgentEnv(warehouse(loss=0, wall_db=0, sigma=0)) as env:
            env.reset()
            for _ in range(5):
                obs, *_ = env.step(dict(Scout=1, Relay=3))
            self.assertTrue(obs["Relay"].mask[2])
            target = obs["Relay"].targets[2]
            self.assertNotEqual(target, env.nav["Relay"].goal)
            env.radio.loss = 1
            env.step(dict(Scout=0, Relay=2))
            self.assertEqual(env.nav["Relay"].goal, target)
            for _ in range(3):
                action = 2 if env.decisions["Relay"].mask[2] else 0
                obs, *_ = env.step(dict(Scout=0, Relay=action))
            self.assertEqual(env.inboxes["Relay"]["status"], "stale")
            self.assertIsNone(obs["Relay"].targets[2])
            self.assertEqual(env.intent["Relay"], "hold")

    def test_three_distinct_photos_and_ack_on_return(self):
        env = self.env
        obs, _ = env.reset()
        total = 0.
        for _ in range(DEADLINE):
            mask = obs["Scout"].mask
            action = next(i for i in (2, 1, 3, 0) if mask[i])
            deploy = 3 if obs["Relay"].mask[3] else 0
            obs, rewards, done, _, info = env.step(dict(Scout=action, Relay=deploy))
            total += info["team_reward"]
            if done:
                break
        self.assertEqual(info["outcome"], "success")
        self.assertEqual(len(set(env.photos.values())), 3)
        self.assertEqual(info["confirmed"], 3)
        self.assertGreater(total, 100)
        for panel, tr in env.transfers.items():
            self.assertEqual(tr.received, env.photos[panel])
            self.assertTrue(tr.confirmed)
            self.assertLess(env.events[panel]["received"], env.events[panel]["confirmed"])
        self.assertTrue(math.isclose(env.time, max(e["confirmed"] for e in env.events.values())))
        with self.assertRaises(RuntimeError):
            env.step(HOLD)
