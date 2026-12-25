import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from relay_on_me.dashboard.training import monitor
from relay_on_me.inspection02.policy import Decision, RELAY_ACTIONS, SCOUT_ACTIONS

HAS_TORCH = importlib.util.find_spec("torch") is not None
if HAS_TORCH:
    import torch
    from relay_on_me.learning.ppo import clipped_loss, gae
    from relay_on_me.learning.trainer import Config, schedule, train


class ShortPool:
    """Two independent episode lengths so one slot finishes before its peer."""
    def __init__(self, specs, mode, *, state_version=1):
        self.states = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def views(self, i):
        self.states[i] = np.full(115, self.ticks[i] + i, dtype=np.float32)
        return {r: Decision(self.states[i][:n], actions, np.ones(len(actions), dtype=bool), ())
                for r, n, actions in (("Scout", 43, SCOUT_ACTIONS), ("Relay", 58, RELAY_ACTIONS))}

    def reset(self, seeds, *, specs):
        self.ticks = dict.fromkeys(seeds, 0)
        return {i: (self.views(i), {}) for i in seeds}

    def step(self, actions):
        result = {}
        for i, pair in actions.items():
            self.ticks[i] += 1
            done = self.ticks[i] == 2 + i
            info = dict(outcome="timeout" if done else None, elapsed_s=self.ticks[i],
                        confirmed=0, events={}, distance_m={}, team_reward=-1.)
            result[i] = self.views(i), {k: -float(v) for k, v in pair.items()}, done, False, info
        return result


@unittest.skipUnless(HAS_TORCH, "Optional PyTorch dependencies required")
class TrainerTest(unittest.TestCase):
    def test_choice_steps_exclude_forced_actions_and_padding(self):
        class MaskedPool(ShortPool):
            def views(self, i):
                obs = super().views(i)
                if self.ticks[i] == 0:
                    obs["Scout"].mask[1:] = False
                if i == 1:
                    obs["Relay"].mask[1:] = False
                return obs

        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        with tempfile.TemporaryDirectory() as tmp, patch("relay_on_me.learning.trainer.ParallelEnv", MaskedPool):
            train("choices", root=Path(tmp), config=Config(workers=2, epochs=2),
                  updates=1, eval_episodes=0)
            episodes = json.loads((Path(tmp)/"choices"/"episodes.jsonl").read_text())["train"]
            self.assertEqual([(r["steps"], r["choice_steps"]) for r in episodes],
                             [(2, {"Scout": 1, "Relay": 2}), (3, {"Scout": 2, "Relay": 0})])

    def test_gae_per_rover_and_terminal_mask(self):
        r = torch.tensor([[1., 2.], [3., 4.]])
        v = torch.tensor([[.2, .4], [.6, .8]])
        adv, targets = gae(r, v, .5, 1.)
        torch.testing.assert_close(targets, torch.tensor([[2.5, 4.], [3., 4.]]))
        torch.testing.assert_close(adv, targets - v)
        _, td = gae(r, v, .5, 0.)
        torch.testing.assert_close(td, torch.tensor([[1.3, 2.4], [3., 4.]]))

    def test_signed_clipping(self):
        ratio = torch.tensor([1.5, .5, 1.5, .5])
        loss = clipped_loss(ratio.log(), torch.zeros(4), torch.tensor([1., -1., -1., 1.]), .2)
        self.assertAlmostEqual(loss.item(), -(1.2 - .8 - 1.5 + .5) / 4)

    def test_split_schedule_and_random_access(self):
        training = schedule("train", 7, 0, 100)
        self.assertEqual(len({s["seed"] for s in training}), 100)
        self.assertEqual(training[98:] + schedule("train", 7, 100, 4),
                         schedule("train", 7, 98, 6))
        val = schedule("eval", 7, 0, 20)
        for field in (lambda s: s["seed"], lambda s: s["radio"]["seed"]):
            self.assertTrue(set(map(field, training)).isdisjoint(map(field, val)))
        for split in ("test", "ood"):
            with self.assertRaises(ValueError):
                schedule(split, 7, 0, 1)

    @patch("relay_on_me.learning.trainer.ParallelEnv", ShortPool)
    def test_cumulative_step_target_and_final_validation(self):
        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = Config(workers=2, epochs=1)
            path = train("target", root=root, config=cfg, target_steps=11,
                         save_every=2, eval_episodes=2)
            self.assertEqual(path.name, "update-000003.pt")
            self.assertEqual(torch.load(path, weights_only=True)["steps"], 15)
            rows = (root/"target"/"validation.jsonl").read_text().splitlines()
            self.assertEqual([json.loads(r)["checkpoint"] for r in rows],
                             ["update-000002.pt", path.name])
            first = path.with_name("update-000002.pt")
            resumed = train("exact", root=root, resume=first, target_steps=15, eval_episodes=0)
            self.assertEqual(torch.load(resumed, weights_only=True)["steps"], 15)
            for options in (dict(target_steps=0), dict(target_steps=15, resume=path),
                            dict(updates=1, target_steps=10)):
                with self.assertRaises(ValueError):
                    train("invalid", root=root, **options)
            self.assertFalse((root/"invalid").exists())

    @patch("relay_on_me.learning.trainer.ParallelEnv", ShortPool)
    def test_resume_reproduces_weights_and_dashboard(self):
        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            kwargs = dict(root=root/"training", save_every=1, eval_episodes=3)
            path = train("continuous", config=Config(workers=2, epochs=2, minibatch=3),
                         updates=2, **kwargs)
            first = path.with_name("update-000001.pt")
            resumed = train("branch", updates=1, resume=first, **kwargs)
            a, b = [torch.load(p, weights_only=True) for p in (path, resumed)]
            self.assertEqual((a["episodes"], a["steps"]), (4, 10))
            for key in ("model", "optimizer", "cpu_rng"):
                torch.testing.assert_close(a[key], b[key], rtol=0, atol=0)
            report = monitor(root, {"run": "continuous"})
            self.assertEqual((report["updates"], report["skipped"]), (2, 0))
            self.assertEqual(report["checkpoints"][0]["validation"]["count"], 3)
            self.assertEqual(report["history"][-1]["reward"], -2.5)
            self.assertTrue(report["checkpoints"][0]["available"])
            rows = (resumed.parent.parent/"episodes.jsonl").read_text().splitlines()
            self.assertEqual([r["steps"] for r in json.loads(rows[0])["train"]], [2, 3])
            with self.assertRaises(FileExistsError):
                train("continuous", updates=1, **kwargs)
