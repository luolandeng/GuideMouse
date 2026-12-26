"""Offline checks for verified dependency downloads and custom pip configuration."""

import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import setup_guide as setup


class InstallerTests(unittest.TestCase):
    def test_wheel_inventory(self):
        files = json.loads(setup.LOCK.read_bytes())
        names = [url.split("/")[-1] for url in files]
        self.assertEqual(len(names), len(set(names)))
        for pin in (ROOT / "requirements.txt").read_text("utf8").splitlines():
            self.assertTrue(any(name.startswith(pin.replace("==", "-") + "-") for name in names))
        for url, digest in files.items():
            self.assertTrue(url.startswith("https://files.pythonhosted.org/packages/"))
            self.assertRegex(digest, r"^[a-f0-9]{64}$")

    def test_reject_bad_download(self):
        url = next(iter(json.loads(setup.LOCK.read_bytes())))
        with tempfile.TemporaryDirectory() as d:
            with patch.object(setup, "urlopen", return_value=io.BytesIO(b"test")):
                with self.assertRaises(ValueError):
                    setup.download(Path(d), url, "0" * 64)
            self.assertEqual(list(Path(d).iterdir()), [])
            with patch.object(setup, "urlopen", return_value=io.BytesIO(b"test")):
                setup.download(Path(d), url, hashlib.sha256(b"test").hexdigest())
            self.assertEqual(next(Path(d).iterdir()).read_bytes(), b"test")

    def test_no_custom_index_override(self):
        with patch.dict(os.environ, PIP_NO_INDEX="1"), patch.object(setup, "urlopen") as fetch:
            self.assertFalse(setup.fast_install([], []))
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
