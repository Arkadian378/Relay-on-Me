import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from relay_on_me import models


class ModelTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = root/"local"/"update-000400.pt"
        self.data = b"example checkpoint"
        source = dict(update=400, sha256=hashlib.sha256(self.data).hexdigest())
        protocol = root/"protocol.json"
        protocol.write_text(json.dumps({"sources": {"state3": {"7": source}}}))
        self.enterContext(patch.object(models, "PROTOCOL", protocol))
        self.enterContext(patch.object(models, "checkpoint", return_value=self.path))
        self.fetch = self.enterContext(patch.object(models.urllib.request, "urlopen"))

    def test_download_then_reuse_offline(self):
        self.fetch.return_value = io.BytesIO(self.data)
        self.assertEqual(models.ensure("state3"), self.path)
        self.assertEqual(self.path.read_bytes(), self.data)
        models.ensure("state3")
        models.ensure("state3", check=True)
        self.fetch.assert_called_once_with(
            models.RELEASE + "/state3-seed7-update-000400.pt", timeout=60)

    def test_keep_existing_weights(self):
        with self.assertRaises(FileNotFoundError):
            models.ensure("state3", check=True)
        self.path.parent.mkdir()
        self.path.write_bytes(b"other training run")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            models.ensure("state3")
        self.fetch.assert_not_called()
        self.assertEqual(self.path.read_bytes(), b"other training run")

    def test_bad_download_leaves_no_checkpoint_or_temp_files(self):
        for limit in (models.MAX_BYTES, 2):
            self.fetch.return_value = io.BytesIO(b"wrong file")
            with patch.object(models, "MAX_BYTES", limit), self.assertRaises(ValueError):
                models.ensure("state3")
            self.assertEqual(list(self.path.parent.iterdir()), [])
