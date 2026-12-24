import unittest

from relay_on_me.learning.lr_sweep import ARMS, SEEDS, contrast, summarize, verify
from tests.test_evaluation_report import episode


class LearningRateSweepTest(unittest.TestCase):
    def setUp(self):
        self.case = dict(seed=5, family="office", shape="u", radio=dict(seed=42, wall_db=12))
        self.rows = []
        for seed in SEEDS:
            for arm in ARMS:
                # Only the pilot gains a mission. Seed 7 loses one.
                loss = (seed, arm) in ((42, "constant"), (7, "lr"))
                self.rows.append(dict(episode(self.case, f"{arm}-{seed}", 0, 2 if loss else 3),
                                      steps=1, masks=[[2, 1]], coordination=dict(crossing=False,
                                      ready_s=None, granted_s=None, accepted_s=None, arrived_s=None,
                                      support_steps=0)))

    def test_pilot_separated_and_cases_paired(self):
        result, rows = summarize([self.case], reversed(self.rows))
        self.assertEqual(len(rows), 9)
        self.assertEqual(result["replication"]["seeds"], [7, 123])
        self.assertEqual(result["replication"]["pairs"][0]["success_pp"], -50.)
        self.assertEqual(result["pooled"]["pairs"][0]["success_pp"], 0.)
        changed = result["pooled"]["pairs"][0]["changed_cases"]
        self.assertEqual([(r["init_seed"], r["gained"]) for r in changed], [(7, False), (42, True)])
        self.assertEqual(result["pooled"]["pairs"][1]["lost"], [5])
        with self.assertRaisesRegex(ValueError, "Unmatched"):
            contrast(dict(lr=[rows[0]], constant=[rows[-1]]), "constant")

    def test_reject_incomplete_or_different_radio_cases(self):
        with self.assertRaises(ValueError):
            summarize([self.case], self.rows[:-1])
        self.rows[0]["spec"] = dict(self.case, radio=dict(seed=99, wall_db=12))
        with self.assertRaises(ValueError):
            summarize([self.case], self.rows)

    def test_same_optimizer_and_update_budget(self):
        training = {}
        for seed in SEEDS:
            results = {arm: dict(update=450 if arm == "start" else 500, count=20) for arm in ARMS}
            results["lr"]["schedule"] = dict(lr_end=.00006)
            cfg = dict(init_seed=seed, seed=7, lr=.0003, entropy=.01, epochs=4)
            training[seed] = dict(config=cfg, results=results, training_episodes=300)
        verify(training)
        training[123]["config"]["epochs"] = 3
        with self.assertRaises(ValueError):
            verify(training)
        training[123]["config"]["epochs"] = 4
        training[7]["results"]["lr"]["schedule"]["lr_end"] = .00003
        with self.assertRaises(ValueError):
            verify(training)
