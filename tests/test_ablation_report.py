import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from relay_on_me.learning.ablation_report import audit_first, compare, incentive, step_endpoint
from tests.test_evaluation_report import episode


class AblationTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_folder(self, arm, steps, target=10):
        folder = self.root/(arm or "full")
        (folder/"checkpoints").mkdir(parents=True)
        cfg = dict(config=dict(workers=1, mode="state", state_version=3, seed=7, ablation=arm),
                   target_steps=target, updates=None, eval_episodes=1, resume=None)
        (folder/"config.json").write_text(json.dumps(cfg))
        first = dict(update=1, train=[dict(spec=dict(split="train"), steps=steps[0], acks=1, reward=2)])
        (folder/"episodes.jsonl").write_text(json.dumps(first))
        with (folder/"metrics.jsonl").open("w") as file:
            for i, step in enumerate(steps, 1):
                name = f"update-{i:06d}.pt"
                print(json.dumps(dict(episodes=i, step=step, checkpoint=name)), file=file)
        (folder/"checkpoints"/name).touch()
        return folder, cfg

    def test_require_complete_budget_and_final_weights(self):
        for arm, steps in (("early", [4, 9]), ("late", [10, 13]), ("decreasing", [5, 4, 10])):
            folder, cfg = self.run_folder(arm, steps)
            with self.assertRaises(ValueError):
                step_endpoint(folder, cfg)
        folder, cfg = self.run_folder(None, [5, 11])
        (folder/"checkpoints"/"update-000002.pt").unlink()
        with self.assertRaises(ValueError):
            step_endpoint(folder, cfg)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "Trainer schedule requires Torch")
    def test_pair_only_budget_endpoints_with_different_updates(self):
        from relay_on_me.learning.trainer import schedule
        case = schedule("eval", 7, 0, 1)[0]
        full, _ = self.run_folder(None, [5, 11])
        alt, _ = self.run_folder("no-crossing", [3, 6, 10])
        for folder, count in ((full, 2), (alt, 3)):
            with (folder/"validation.jsonl").open("w") as file:
                for i in range(1, count+1):
                    win = folder == full and i == count
                    row = episode(case, "policy", 0, 3 if win else 2)
                    print(json.dumps(dict(checkpoint=f"update-{i:06d}.pt", episodes=[row])), file=file)
        result = compare(full, [alt])["arms"]["no-crossing"]["validation"]
        self.assertEqual(list(result), ["target_steps"])
        entry = result["target_steps"]
        self.assertEqual(entry["endpoints"]["full"]["steps"], 11)
        self.assertEqual(entry["endpoints"]["alternative"]["checkpoint"], "update-000003.pt")
        self.assertEqual(entry["delta"]["gained"], [case["seed"]])

    def test_only_confirmed_photos_pay(self):
        events = dict(A=dict(confirmed=7.,latency_s=6.,ack_at_panel=True),
                      B=dict(confirmed=65.,latency_s=31.,ack_at_panel=False),C=dict(capture=90.))
        self.assertEqual(incentive(events,"no-speed"),4.5)
        self.assertEqual(incentive(events,"no-bonus"),20)
        row = dict(events=events,steps=180,acks=2,spec=dict(split="train"),outcome="timeout",
                   distance_m={},coordination={},reward=25)
        other = dict(row,reward=5)
        audit_first([row],"no-bonus",[other])
        with self.assertRaises(ValueError):
            audit_first([row],"no-speed",[other])
        with self.assertRaises(ValueError):
            audit_first([row],"no-bonus",[dict(other,steps=160)])
        with self.assertRaises(ValueError):
            audit_first([row],"no-guards",[dict(other,spec=dict(split="eval"))])
