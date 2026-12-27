import json
from pathlib import Path
import tempfile
import unittest

from relay_on_me.inspection02.replay import build_replay, recorded_run


class ReplayTest(unittest.TestCase):
    def test_only_received_images_and_demo_commands_are_embedded(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"state3"
            folder.mkdir()
            summary = dict(method="state3", demo=dict(phase="after Relay"),
                           events=dict(A=dict(received=0), B=dict(capture=0)))
            trace = dict(t=0, scout=[1, 2, 0], relay=[3, 4, 0],
                         links={k: dict(dbm=-53) for k in ("sb", "sr", "rb")},
                         progress={}, policy=dict(Scout=["hold", None]))
            (folder/"summary.json").write_text(json.dumps(summary))
            (folder/"trace.jsonl").write_text(json.dumps(trace))
            (folder/"base_A.jpg").write_bytes(b"abc")
            (folder/"scout_B.jpg").write_bytes(b"pending")
            run = recorded_run(folder)
            self.assertEqual(run["events"]["A"]["image"], "YWJj")
            self.assertNotIn("image", run["events"]["B"])
            self.assertEqual(run["samples"][0][11], trace["policy"])
            build_replay(folder.parent)
            page = (folder.parent/"inspection02.html").read_text(encoding="utf-8")
            self.assertIn("YWJj", page)
            self.assertNotIn("/*DATA*/null", page)
            del summary["demo"]
            summary["method"] = "reactive"
            del trace["policy"]
            (folder/"summary.json").write_text(json.dumps(summary))
            (folder/"trace.jsonl").write_text(json.dumps(trace))
            self.assertEqual(recorded_run(folder)["samples"][0], run["samples"][0][:11])
