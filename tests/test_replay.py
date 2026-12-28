import json
from pathlib import Path
import tempfile
import unittest

from relay_on_me.inspection01.replay import build_replay as build_single_panel_replay
from relay_on_me.inspection02.replay import build_replay, recorded_run
from relay_on_me.inspection02.showcase import build_showcase
from unittest.mock import patch


class ReplayTest(unittest.TestCase):
    def test_single_panel_replay_uses_english_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"direct"
            folder.mkdir()
            (folder/"summary.json").write_text(json.dumps(dict(method="direct", bytes_at_base=0)))
            (folder/"trace.jsonl").write_text("")
            build_single_panel_replay(folder.parent)
            page = (folder.parent/"inspection.html").read_text(encoding="utf-8")
            self.assertIn('<html lang="en">', page)
            self.assertIn('<button id="play">Play</button>', page)
            self.assertIn('aria-label="Mission time"', page)

    def test_showcase_is_portable_and_rejects_unconfirmed_photos(self):
        run = dict(method="state3", outcome="success", hz=10, elapsed_s=.1, deadline_s=180,
                   demo=dict(live=False, physics="local MuJoCo", radio="synthetic",
                             assumed_yaw_rad=0, phase="after Relay", recording="</script>"),
                   events={p: dict(image="YWJj", confirmed=.1) for p in "ABC"},
                   radio=dict(wall_db=38), samples=[[0], [.1]])
        with tempfile.TemporaryDirectory() as tmp, patch(
                "relay_on_me.inspection02.showcase.recorded_run", return_value=run):
            page = build_showcase(Path(tmp)).read_text(encoding="utf-8")
            self.assertIn("export function world(", page)
            self.assertNotIn("/*RECORDING*/null", page)
            self.assertEqual(page.count("</script>"), 1)
            del run["events"]["C"]["confirmed"]
            with self.assertRaises(ValueError):
                build_showcase(Path(tmp))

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
            self.assertIn('<html lang="en">', page)
            self.assertIn('<button id="play">Play</button>', page)
            self.assertIn('aria-label="Mission time"', page)
            self.assertIn("YWJj", page)
            self.assertNotIn("/*DATA*/null", page)
            del summary["demo"]
            summary["method"] = "reactive"
            del trace["policy"]
            (folder/"summary.json").write_text(json.dumps(summary))
            (folder/"trace.jsonl").write_text(json.dumps(trace))
            self.assertEqual(recorded_run(folder)["samples"][0], run["samples"][0][:11])
