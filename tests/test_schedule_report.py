from copy import deepcopy
from dataclasses import dataclass
import unittest

from relay_on_me.learning.schedule_report import audit
from relay_on_me.learning.schedules import Annealing


@dataclass
class Parameters:
    workers: int = 1
    lr: float = .03
    entropy: float = .01


class BranchTests(unittest.TestCase):
    def setUp(self):
        self.control = [dict(update=i, train=[dict(spec=dict(split="train", seed=i), steps=10)])
                        for i in (1, 2)]
        self.branch = deepcopy(self.control)
        self.branch[0].update(lr=.03, entropy=.005)
        self.branch[1].update(lr=.03, entropy=0.)
        self.branch[1]["train"][0]["steps"] = 12

    def check(self):
        return audit(self.control, self.branch, 100, Parameters(), Annealing(100, 120, entropy_end=0.))

    def test_equal_episodes_allow_different_steps(self):
        self.assertEqual(self.check(), 122)

    def test_reject_early_divergence_and_changed_scenarios(self):
        self.branch[0]["train"][0]["steps"] = 11
        with self.assertRaisesRegex(ValueError, "first rollout"):
            self.check()
        self.branch[0]["train"][0]["steps"] = 10
        self.branch[1]["train"][0]["spec"]["seed"] = 3
        with self.assertRaisesRegex(ValueError, "scenarios"):
            self.check()

    def test_reject_second_change(self):
        self.branch[1]["lr"] = .01
        with self.assertRaisesRegex(ValueError, "schedule"):
            self.check()
