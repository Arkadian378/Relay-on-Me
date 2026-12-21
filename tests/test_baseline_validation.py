import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from relay_on_me import ROOT
from relay_on_me.diagnostics.validate_baselines import ReferencePolicy, replay, setup
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.mission import DWELL, run
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.warehouse import ARCHIVE


class ReferencePolicyTest(unittest.TestCase):
    def test_departure_and_ack_rules(self):
        wait = ReferencePolicy("direct", False, 2)
        immediate = ReferencePolicy("return", False, 2)
        mask = [True, True, False, True]
        events = {"A": dict(capture=1)}
        self.assertEqual(wait.scout(mask, 2, events), 0)
        self.assertEqual(wait.scout(mask, 1 + DWELL, events), 1)
        self.assertEqual(immediate.scout(mask, 2, events), 1)
        events["A"]["confirmed"] = 2
        self.assertEqual(wait.scout(mask, 2, events), 1)
        events.update(B=dict(capture=10), C=dict(capture=20, confirmed=25))
        mask[1] = False
        self.assertEqual(wait.scout(mask, 26, events), 0)
        self.assertEqual(immediate.scout(mask, 26, events), 3)

    def test_beacon_thresholds_and_next_site(self):
        policy = ReferencePolicy("reactive", False, 2)
        mask = [True] * 7
        lost = [(True, False)]
        good = [(True, True)]
        self.assertEqual(policy.relay(mask, lost * 4), 0)
        self.assertEqual(policy.relay(mask, lost), 3)
        self.assertEqual(policy.relay(mask, good * 3), 3)
        self.assertEqual(policy.relay(mask, good), 0)
        mask[3] = False
        self.assertEqual(policy.relay(mask, lost * 5), 0)
        self.assertEqual(policy.relay(mask, lost * 5), 4)


@unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
class ReferenceSetupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = generate("warehouse", 7, shape="u", version=2)

    def test_fixed_relay_starts_calibrated_with_no_drive_actions(self):
        with MultiAgentEnv(self.layout, "vision", setup=setup("fixed")) as env:
            obs, _ = env.reset()
            self.assertLess(math.dist(self.layout.fixed_xy, env.poses["Relay"][:2]), .001)
            self.assertEqual(env.local["Relay"].pose_xy_yaw[:2], self.layout.fixed_xy)
            self.assertEqual(obs["Relay"].mask.sum(), 1)
            self.assertGreater(env.peers.sent, 0)

    def test_direct_transfer_has_no_peer_packets_or_relay_hops(self):
        for method in ("direct", "return"):
            self.assertEqual(setup(method), "direct")
        for method in ("deploy", "reactive"):
            self.assertEqual(setup(method), "mobile")
        with MultiAgentEnv(self.layout, setup="direct") as env:
            obs, _ = env.reset()
            for _ in range(40):
                if obs["Scout"].mask[2]:
                    break
                obs, *_ = env.step(dict(Scout=1, Relay=0))
            env.step(dict(Scout=2, Relay=0))
            self.assertEqual(env.transfers["A"].path, ("sb", "sb"))
            self.assertEqual(env.peers.sent, 0)
            self.assertEqual(obs["Relay"].mask.sum(), 1)

    def test_closed_loop_reference_trace_replays_and_detects_a_changed_link(self):
        args = SimpleNamespace(seed=7, sigma=2, loss=.02, from_playground=False, depart=False)
        with tempfile.TemporaryDirectory() as tmp, MultiAgentEnv(self.layout, setup="direct") as env:
            folder = Path(tmp) / "return"
            summary = run(env.model, env.prefixes, env._camera(), "return", args,
                          self.layout.channel, self.layout.fixed_xy[0], folder, self.layout)
            trace = folder / "trace.jsonl"
            result = replay(env, summary, trace)
            self.assertEqual(env.coverage.summary(), summary["coverage"])
            self.assertFalse(result["first_mismatch_s"])
            self.assertFalse(result["different_jpegs"])
            self.assertEqual(result["samples"], int(summary["elapsed_s"] * summary["hz"]) + 1)
            with trace.open(encoding="utf-8") as stream:
                first = stream.readline()
            trace.write_text(first.replace('"sr":', '"missing":'), encoding="utf-8")
            broken = replay(env, summary, trace)["first_mismatch_s"]
            self.assertEqual(broken["radio"], 0)
            self.assertIn("elapsed_s", broken)
