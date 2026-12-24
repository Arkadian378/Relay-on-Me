import importlib.util
import unittest

from relay_on_me.learning.ablation_sweep import VARIANTS, checkpoints, validate_sources
from relay_on_me.learning.cooperation import panel
from relay_on_me.learning.evaluate import eval_cases


def sources():
    result = {}
    for arm in VARIANTS:
        selected = "b" if arm == "no-crossing" else "a"
        for name, roles in checkpoints(selected, "b").items():
            result[f"{arm}-7-{roles[0]}"] = dict(variant=arm, init_seed=7, run=arm, roles=roles,
                                                 steps=10 if name == "a" else 20)
    return result


class AblationSweepTest(unittest.TestCase):
    def test_shared_checkpoint_has_two_roles_and_one_source(self):
        labels, seeds = validate_sources(sources())
        self.assertEqual(seeds, [7])
        self.assertEqual(len(set(labels.values())), 5)
        self.assertEqual(labels["no-crossing", 7, "selected"], labels["no-crossing", 7, "final"])
        self.assertNotEqual(labels["full", 7, "selected"], labels["full", 7, "final"])

    def test_reject_incomplete_or_mixed_runs(self):
        data = sources()
        del data["full-7-final"]
        with self.assertRaises(ValueError):
            validate_sources(data)
        for fields in (dict(steps=20), dict(run="different"), dict(roles=["final"]),
                       dict(variant="unknown"), dict(init_seed=123)):
            data = sources()
            data["full-7-selected"].update(fields)
            with self.assertRaises(ValueError):
                validate_sources(data)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "Trainer schedule requires Torch")
    def test_all_previous_radio_streams_are_excluded(self):
        original = eval_cases(7, 20)
        old = {s["radio"]["seed"] for s in original + panel(7, 6, 0)}
        cases = panel(7, 3, 6)
        self.assertEqual(len({s["radio"]["seed"] for s in cases} - old), 60)
        self.assertEqual([s["seed"] for s in cases], [s["seed"] for s in original]*3)
        self.assertEqual({s["split"] for s in cases}, {"eval"})
