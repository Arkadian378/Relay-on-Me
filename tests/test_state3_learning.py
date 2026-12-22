import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from relay_on_me import ROOT
from relay_on_me.inspection02.warehouse import ARCHIVE

if importlib.util.find_spec("torch"):
    import torch
    from relay_on_me.learning.evaluate import policies
    from relay_on_me.learning.networks import MAPPO
    from relay_on_me.learning.trainer import Config, train


@unittest.skipUnless(importlib.util.find_spec("torch"), "Optional PyTorch dependencies required")
class State3LearningTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(torch.set_num_threads,torch.get_num_threads())
        torch.set_num_threads(1)

    def test_expanded_inputs_and_support_gradient(self):
        model = MAPPO(state_version=3)
        self.assertEqual(model.central_size,135)
        self.assertEqual(model(torch.randn(2,135)).shape,(2,2))
        for role,size,n in (("Scout",50,4),("Relay",70,8)):
            actor = model.actors[role]
            mask = torch.ones(3,n,dtype=torch.bool)
            mask[0,-1] = False
            prob = actor(torch.randn(3,size),mask).probs
            self.assertEqual(prob[0,-1].item(),0.)
            prob[1:,-1].sum().backward()
            self.assertGreater(actor.policy[-1].weight.grad[-1].abs().sum(),0)
        with self.assertRaises(ValueError):
            Config(state_version=2,ablation="no-speed")

    @unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
    def test_train_validate_reload_and_exact_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = dict(root=Path(tmp),save_every=1,eval_episodes=1)
            config = Config(state_version=3,workers=2,epochs=1,ablation="no-gate")
            final = train("continuous",config=config,updates=2,**args)
            branch = train("resume",resume=final.with_name("update-000001.pt"),updates=1,**args)
            models,_ = policies([branch])
            self.assertEqual(models["initial"].ablation,"no-gate")
            self.assertEqual(models["update-000002"].state_version,3)
            a,b = [torch.load(path,weights_only=True) for path in (final,branch)]
            torch.testing.assert_close(a["model"],b["model"],rtol=0,atol=0)
            for key in ("actors.Scout.policy.0.weight","actors.Relay.policy.0.weight","critic.0.weight"):
                self.assertFalse(torch.equal(a["model"][key],models["initial"].state_dict()[key]))
            validation = json.loads((branch.parent.parent/"validation.jsonl").read_text())
            self.assertIn("coordination",validation["episodes"][0])
            self.assertEqual(validation["episodes"][0]["spec"]["split"],"eval")
