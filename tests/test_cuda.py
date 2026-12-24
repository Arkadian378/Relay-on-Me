import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from relay_on_me import ROOT
from relay_on_me.inspection02.warehouse import ARCHIVE

HAS_TORCH = importlib.util.find_spec("torch") is not None
if HAS_TORCH:
    import torch
    from relay_on_me.diagnostics.check_cuda import cuda_info, parity
    from relay_on_me.diagnostics.check_networks import check
    from relay_on_me.learning.trainer import Config, train
    from tests.test_trainer import ShortPool


@unittest.skipUnless(HAS_TORCH,"Requires PyTorch")
class CudaTest(unittest.TestCase):
    @patch("torch.cuda.is_available",return_value=False)
    def test_requires_available_device(self,available):
        with self.assertRaisesRegex(RuntimeError,"No CUDA"):
            cuda_info()

    @unittest.skipUnless(HAS_TORCH and torch.cuda.is_available(),"Requires CUDA")
    @unittest.skipUnless(ARCHIVE.exists() or (ROOT/".dist/scene.zip").exists(),"No scene")
    def test_local_models_match_and_learn(self):
        self.addCleanup(torch.set_num_threads,torch.get_num_threads())
        torch.set_num_threads(1)
        self.assertGreater(cuda_info()["memory_mib"],0)
        for mode,version in (("state",3),("vision",1),("vision",3)):
            self.assertEqual(set(parity(mode,version,7)),{"Scout","Relay","critic"})
            result = check(mode,"cuda",12,state_version=version)
            self.assertEqual(result["state_version"],version)
            self.assertEqual(result["transitions"],12)

    @unittest.skipUnless(HAS_TORCH and torch.cuda.is_available(),"Requires CUDA")
    @patch("relay_on_me.learning.trainer.ParallelEnv",ShortPool if HAS_TORCH else None)
    def test_resume_restores_cuda_rng_and_optimizer(self):
        self.addCleanup(torch.set_num_threads,torch.get_num_threads())
        torch.set_num_threads(1)
        with tempfile.TemporaryDirectory() as tmp:
            args = dict(device="cuda",root=Path(tmp),save_every=1,eval_episodes=0)
            final = train("continuous",config=Config(workers=2,epochs=2,minibatch=3),updates=2,**args)
            branch = train("resume",resume=final.with_name("update-000001.pt"),updates=1,**args)
            a,b = [torch.load(path,map_location="cpu",weights_only=True) for path in (final,branch)]
            self.assertIsNotNone(a["cuda_rng"])
            for key in ("model","optimizer","cpu_rng","cuda_rng"):
                torch.testing.assert_close(a[key],b[key],atol=0,rtol=0)
