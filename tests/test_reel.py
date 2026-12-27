import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from relay_on_me.inspection02.reel import FILM_CUES, SCREENS, build, recording


class ReelTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.photo = b"example"
        poses = dict(Scout=[1, 2, 0], Relay=[3, 4, 0])
        event = dict(capture=0, confirmed=.1, sha256=hashlib.sha256(self.photo).hexdigest())
        self.report = dict(stopped=True, policy="state3", backend="mujoco", elapsed_s=.1,
                           poses=poses, events={"A": event}, confirmed=1)
        (self.folder/"layout.json").write_text("{}")
        (self.folder/"trace.jsonl").write_text(json.dumps(dict(poses=poses, t=0, links={})))
        for side in ("scout", "base"):
            (self.folder/f"{side}_A.jpg").write_bytes(self.photo)

    def load(self, **overrides):
        (self.folder/"report.json").write_text(json.dumps(self.report | overrides))
        return recording(self.folder)

    def test_terminal_pose_and_evidence(self):
        data = self.load()
        self.assertEqual(len(data["rows"]), 2)
        self.assertEqual(data["rows"][-1]["scout"], [1, 2, 0])
        self.assertEqual(set(data["photos"]), {"A"})
        for change in (dict(stopped=False), dict(elapsed_s=.2), dict(confirmed=2)):
            with self.assertRaises(ValueError):
                self.load(**change)

    def test_no_substitute_images(self):
        for side in ("scout", "base"):
            path = self.folder/f"{side}_A.jpg"
            path.write_bytes(b"other")
            with self.assertRaises(ValueError):
                self.load()
            path.write_bytes(self.photo)

    def test_extended_edit_uses_recorded_timing_only(self):
        folders = []
        for name, (geometry_id, elapsed, times) in zip(
                ("labyrinth", "industrial", "warehouse"), FILM_CUES):
            folder = self.folder/name
            folder.mkdir()
            folders.append(folder)
            (folder/"layout.json").write_text(json.dumps({"spec": {"family": name}}))
            events = {}
            for panel, (capture, confirmed) in zip("ABC", times):
                events[panel] = self.report["events"]["A"] | dict(capture=capture, confirmed=confirmed)
                for side in ("scout", "base"):
                    (folder/f"{side}_{panel}.jpg").write_bytes(self.photo)
            report = self.report | dict(geometry_id=geometry_id, elapsed_s=elapsed, events=events, confirmed=3)
            (folder/"report.json").write_text(json.dumps(report))
            (folder/"trace.jsonl").write_text("\n".join(
                json.dumps(dict(poses=report["poses"], t=i/10, links={}))
                for i in range(round(10*elapsed))))
        for name in SCREENS:
            (self.folder/f"{name}.jpg").write_bytes(self.photo)
        out = self.folder/"film.html"
        build(folders, self.folder, out, director=True)
        self.assertIn("window.director=", out.read_text(encoding="utf-8"))
        report["events"]["B"]["confirmed"] -= 1
        (folders[-1]/"report.json").write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "Extended captions"):
            build(folders, self.folder, out, director=True)
        build(folders, self.folder, out)
        self.assertNotIn("window.director=", out.read_text(encoding="utf-8"))
