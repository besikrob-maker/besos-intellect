#!/usr/bin/env python3
"""Tests for splitting credential-bearing knowledge URLs."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "split-private-urls.py"


class SplitPrivateUrlsTests(unittest.TestCase):
    def test_credentials_are_moved_and_url_is_sanitized(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, output, secrets = root / "in.json", root / "out.json", root / "private.json"
            source.write_text(json.dumps({"records": [{
                "id": "src-1", "type": "source",
                "url": "https://alice:p%40ss@example.org/a?q=1"
            }]}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output), "--secrets", str(secrets)],
                capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            clean = json.loads(output.read_text(encoding="utf-8"))["records"][0]["url"]
            private = json.loads(secrets.read_text(encoding="utf-8"))["privateUrls"][0]
            self.assertEqual(clean, "https://example.org/a?q=1")
            self.assertEqual(private["recordId"], "src-1")
            self.assertEqual(private["username"], "alice")
            self.assertEqual(private["password"], "p@ss")

    def test_existing_secrets_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, output, secrets = root / "in.json", root / "out.json", root / "private.json"
            source.write_text(json.dumps({"records": []}), encoding="utf-8")
            secrets.write_text("keep", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output), "--secrets", str(secrets)],
                capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(secrets.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main(verbosity=2)
