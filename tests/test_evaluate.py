import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_trainer import ShortPool

HAS_TORCH = importlib.util.find_spec("torch") is not None
if HAS_TORCH:
    import torch
    from relay_on_me.learning.evaluate import eval_cases, policies, policy_episodes
    from relay_on_me.learning.references import check_config
    from relay_on_me.learning.networks import MAPPO
    from relay_on_me.learning.trainer import collect, schedule


@unittest.skipUnless(HAS_TORCH, "Optional PyTorch dependencies required")
class EvaluationTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "checkpoint.pt"
        torch.manual_seed(19)
        self.model = MAPPO("state")
        self.before = {k:v.clone() for k,v in self.model.state_dict().items()}
        with torch.no_grad():
            self.model.actors["Relay"].policy[-1].bias[3] = 10
        self.payload = dict(version=1, config=dict(seed=19), model=self.model.state_dict(),
                            steps=12, update=1, episodes=3)
        torch.save(self.payload, self.path)

    def test_exact_initialization_and_checkpoint_loading(self):
        models, sources = policies([self.path])
        torch.testing.assert_close(models["initial"].state_dict(), self.before, rtol=0, atol=0)
        torch.testing.assert_close(models["update-000001"].state_dict(), self.payload["model"],
                                   rtol=0, atol=0)
        self.assertEqual(sources["initial"], dict(mode="state", seed=19))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            policies([self.path, self.path])
        other = self.path.with_name("other.pt")
        torch.save(dict(self.payload, config=dict(seed=7), update=2), other)
        with self.assertRaisesRegex(ValueError, "seed"):
            policies([self.path, other])

    def test_reference_schedule_rejects_split_and_radio_changes(self):
        cases = eval_cases(19, 20)
        self.assertEqual(len({s["seed"] for s in cases}), 20)
        self.assertEqual({s["split"] for s in cases}, {"eval"})
        self.assertTrue(all("midpoint_dbm" in s["radio"] for s in cases))
        for split in ("test", "ood"):
            altered = [dict(cases[0], split=split)]
            with self.assertRaisesRegex(ValueError, "scenarios"):
                check_config(dict(seed=19, cases=altered))
        cases[-1]["radio"]["seed"] += 1
        with self.assertRaisesRegex(ValueError, "scenarios"):
            check_config(dict(seed=19, cases=cases))

    def test_scenario_seed_independent_of_initial_weights(self):
        other = self.path.with_name("override.pt")
        torch.save(dict(self.payload,config=dict(seed=7,init_seed=19),update=2),other)
        models,sources = policies([other])
        torch.testing.assert_close(models["initial"].state_dict(),self.before,rtol=0,atol=0)
        self.assertEqual(sources["initial"],dict(seed=7,init_seed=19,mode="state"))
        torch.save(dict(self.payload,config=dict(seed=7)),self.path)
        with self.assertRaisesRegex(ValueError,"seed"):
            policies([other,self.path])

    @patch("relay_on_me.inspection02.parallel.ParallelEnv", ShortPool)
    def test_paired_episodes_partial_batch_and_intervention(self):
        models, _ = policies([self.path])
        specs = schedule("eval", 19, 0, 3)
        results = list(policy_episodes(models, specs, 2))
        self.assertEqual(len(results), 12)
        for i, spec in enumerate(specs):
            rows = {r["method"]:r for r in results if r["case"] == i}
            self.assertEqual(len(rows), 4)
            self.assertTrue(all(r["spec"] == spec for r in rows.values()))
            mobile = rows["update-000001"]["actions"]
            parked = rows["update-000001-parked"]["actions"]
            self.assertTrue(all(b == 3 for a,b in mobile))
            self.assertEqual(parked, [[a,0] for a,b in mobile])
        with self.assertRaisesRegex(ValueError, "evaluation"):
            collect(None, self.model, specs, park_relay=True)
