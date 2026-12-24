import importlib.util
import io
import unittest

from relay_on_me import ROOT
from relay_on_me.inspection02.warehouse import ARCHIVE

HAS_TORCH = importlib.util.find_spec("torch") is not None
if HAS_TORCH:
    import torch
    from relay_on_me.diagnostics.check_networks import check
    from relay_on_me.learning.networks import Actor, MAPPO


@unittest.skipUnless(HAS_TORCH, "Optional training dependencies required")
class NetworkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(torch.set_num_threads, torch.get_num_threads())
        torch.set_num_threads(1)

    def setUp(self):
        torch.manual_seed(7)

    def test_masked_batch_and_checkpoint_roundtrip(self):
        for mode in ("state", "vision"):
            model = MAPPO(mode)
            actor = model.actors["Scout"]
            x = torch.randn(3, 43)
            rgb = torch.rand(3, 3, 84, 84) if mode == "vision" else None
            mask = torch.tensor([[1, 0, 0, 0], [1, 1, 0, 1], [1, 0, 1, 0]], dtype=torch.bool)
            dist = actor(x, mask, rgb)
            self.assertEqual(dist.probs.shape, (3, 4))
            self.assertTrue((dist.probs[~mask] == 0).all())
            self.assertTrue(torch.isfinite(dist.entropy()).all())
            self.assertTrue((dist.sample((100,))[:, 0] == 0).all())
            state = torch.randn(3, 115)
            self.assertEqual(model(state).shape, (3, 2))
            buf = io.BytesIO()
            torch.save(model.state_dict(), buf)
            buf.seek(0)
            restored = MAPPO(mode)
            restored.load_state_dict(torch.load(buf, weights_only=True))
            torch.testing.assert_close(restored(state), model(state))
            torch.testing.assert_close(restored.actors["Scout"](x, mask, rgb).probs, dist.probs)

    def test_vision_uses_both_branches_without_sharing_parameters(self):
        model = MAPPO("vision")
        self.check_branches(model, (("Scout", 43, 4), ("Relay", 58, 7)))

    def test_vision3_uses_pixels_for_support(self):
        model = MAPPO("vision", state_version=3)
        self.assertEqual(model.central_size, 135)
        self.check_branches(model, (("Scout", 50, 4), ("Relay", 70, 8)))

    def check_branches(self, model, sizes):
        for role, size, actions in sizes:
            model.zero_grad(set_to_none=True)
            actor = model.actors[role]
            mask = torch.ones(3, actions, dtype=torch.bool)
            x = torch.randn(3, size)
            rgb = torch.rand(3, 3, 84, 84)
            probs = actor(x, mask, rgb).probs
            self.assertEqual(probs.shape, (3, actions))
            self.assertFalse(torch.allclose(probs, actor(x, mask, torch.zeros_like(rgb)).probs))
            probs[:, -1].sum().backward()
            for block in (actor.visual, actor.numeric, actor.policy):
                self.assertGreater(block[0].weight.grad.abs().sum().item(), 0.)
            other = model.actors["Scout" if role == "Relay" else "Relay"]
            self.assertTrue(all(p.grad is None for p in other.parameters()))
            self.assertTrue(all(p.grad is None for p in model.critic.parameters()))

    def test_invalid_inputs(self):
        x = torch.zeros(2, 58)
        mask = torch.ones(2, 7, dtype=torch.bool)
        with self.assertRaises(ValueError):
            Actor("Relay", "vision")(x, mask)
        with self.assertRaises(ValueError):
            Actor("Scout")(x, mask)
        with self.assertRaises(ValueError):
            Actor("Relay")(x, mask.float())
        mask[0] = False
        with self.assertRaises(ValueError):
            Actor("Relay")(x, mask)
        with self.assertRaises(ValueError):
            MAPPO()(x)

    @unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
    def test_real_rollout_and_gradient_updates(self):
        for mode in ("state", "vision"):
            report = check(mode, "cpu", steps=12)
            self.assertEqual(report["transitions"], 12)
            self.assertTrue(all(v > 0 for v in report["max_weight_change"].values()))
