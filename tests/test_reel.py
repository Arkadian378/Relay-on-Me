import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from relay_on_me.inspection02.reel import recording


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
