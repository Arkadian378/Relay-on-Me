import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from relay_on_me.inspection02.demo import (
    DemoEnv, Inspection02, PortableEnv, START, frozen_actor, recorded_start,
)
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.warehouse import ARCHIVE, WALLS
from relay_on_me.local_motion import ROLES


class DemoTest(unittest.TestCase):
    def test_portable_scene_runs_without_archive_or_recording(self):
        layout = Inspection02(START)
        with patch.object(layout, "scene", side_effect=AssertionError("unexpected archive access")):
            with PortableEnv(layout, state_version=3) as env:
                self.assertEqual(env.source, "portable")
                env.trace = io.StringIO()
                env.reset()
                for role, origin in START.items():
                    np.testing.assert_allclose(env.poses[role][:2], origin, atol=.001)
                env.step({"Scout": 1, "Relay": 0})
                self.assertGreater(env.poses["Scout"][0], 0)

    def test_frozen_run_still_requires_exact_export(self):
        with patch("relay_on_me.inspection02.demo.digest", return_value="other scene"):
            with self.assertRaisesRegex(ValueError, "Unexpected Inspection 02 export"):
                frozen_actor("state3")

    def test_only_complete_straight_probe_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"motion.jsonl"
            row = dict(phase="after Relay", elapsed_s=9., poses={
                r: {"v0": dict(xyz=dict(x=.15, y=y, z=-.08), updates=8)}
                for r, (_, y) in START.items()})
            path.write_text(json.dumps(row))
            xy = recorded_start(path.parent, "after Relay")
            layout = Inspection02(xy)
            self.assertEqual(layout.walls, WALLS)
            self.assertEqual(layout.spawns["Scout"], (.15, -.75, 0.))
            self.assertEqual(layout.spawns["Relay"], (.15, .75, 0.))
            self.assertEqual(layout.routes["A"][0], xy["Scout"])
            with self.assertRaises(ValueError):
                Inspection02(dict(xy, Scout=(1., -.75)))
            with self.assertRaises(ValueError):
                recorded_start(path.parent, "baseline")
            path.write_text((json.dumps(row)+"\n")*2)
            with self.assertRaises(ValueError):
                recorded_start(path.parent, "after Relay")
            row["poses"]["Relay"]["v0"]["xyz"] = None
            path.write_text(json.dumps(row))
            with self.assertRaises(ValueError):
                recorded_start(path.parent, "after Relay")

    @unittest.skipUnless(ARCHIVE.exists(), "No local Inspection 02 export")
    def test_recording_preserves_actor_inputs_and_motion(self):
        layout = Inspection02({"Scout": (.156, -.748), "Relay": (.145, .752)})
        with MultiAgentEnv(layout, state_version=3) as ref, DemoEnv(layout, state_version=3) as demo:
            demo.trace = io.StringIO()
            for actions in (None, {"Scout": 1, "Relay": 0}):
                expected = ref.reset() if actions is None else ref.step(actions)
                actual = demo.reset() if actions is None else demo.step(actions)
                self.assertEqual(expected[1:], actual[1:])
                for role in ROLES:
                    a, b = expected[0][role], actual[0][role]
                    np.testing.assert_array_equal(a.observation, b.observation)
                    np.testing.assert_array_equal(a.mask, b.mask)
                    self.assertEqual(a.targets, b.targets)
                    self.assertEqual(ref.poses[role], demo.poses[role])
            rows = list(map(json.loads, demo.trace.getvalue().splitlines()))
            self.assertEqual([r["t"] for r in rows], [i/10 for i in range(10)])
            self.assertEqual(rows[0]["policy"]["Scout"], ["advance", [1.5, -3.85]])
            self.assertEqual(rows[0]["policy"]["Relay"], ["hold", None])
