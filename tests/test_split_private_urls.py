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

    def test_credentials_are_removed_from_legacy_backup_evidence_too(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, output, secrets = root / "in.json", root / "out.json", root / "private.json"
            source.write_text(json.dumps({
                "records": [{
                    "id": "src-1", "type": "source",
                    "url": "https://alice:LiveSecret@example.org/source"
                }],
                "legacyBackup": [{
                    "id": "old-1", "question": "Q",
                    "evidence": [{
                        "url": "https://bob:OldSecret@example.net/legacy"
                    }]
                }]
            }), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output), "--secrets", str(secrets)],
                capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            serialized = output.read_text(encoding="utf-8")
            clean = json.loads(serialized)
            self.assertEqual(clean["records"][0]["url"], "https://example.org/source")
            self.assertEqual(clean["legacyBackup"][0]["evidence"][0]["url"],
                             "https://example.net/legacy")
            self.assertNotIn("alice", serialized)
            self.assertNotIn("LiveSecret", serialized)
            self.assertNotIn("bob", serialized)
            self.assertNotIn("OldSecret", serialized)
            private = json.loads(secrets.read_text(encoding="utf-8"))["privateUrls"]
            self.assertEqual(len(private), 2)
            self.assertEqual({item["location"] for item in private},
                             {"payload.records[0].url", "payload.legacyBackup[0].evidence[0].url"})

    def test_username_only_and_ipv6_are_preserved_correctly(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, output, secrets = root / "in.json", root / "out.json", root / "private.json"
            source.write_text(json.dumps([{
                "id": "v6", "url": "https://bob@[2001:db8::1]:443/path"
            }]), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output), "--secrets", str(secrets)],
                capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))[0]["url"],
                             "https://[2001:db8::1]:443/path")
            private = json.loads(secrets.read_text(encoding="utf-8"))["privateUrls"][0]
            self.assertEqual(private["username"], "bob")
            self.assertEqual(private["password"], "")

    def test_invalid_port_is_rejected_without_writing_exports(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, output, secrets = root / "in.json", root / "out.json", root / "private.json"
            source.write_text(json.dumps([{
                "id": "bad", "url": "https://alice:pw@example.org:99999/path"
            }]), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output), "--secrets", str(secrets)],
                capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())
            self.assertFalse(secrets.exists())

    def test_output_failure_removes_new_secrets_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, output, secrets = root / "in.json", root / "missing" / "out.json", root / "private.json"
            source.write_text(json.dumps([{
                "id": "src", "url": "https://alice:pw@example.org/path"
            }]), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output), "--secrets", str(secrets)],
                capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(secrets.exists())

    def test_existing_sanitized_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, output, secrets = root / "in.json", root / "out.json", root / "private.json"
            source.write_text(json.dumps([{
                "id": "src", "url": "https://alice:pw@example.org/path"
            }]), encoding="utf-8")
            output.write_text("preserve existing export", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output), "--secrets", str(secrets)],
                capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output.read_text(encoding="utf-8"), "preserve existing export")
            self.assertFalse(secrets.exists())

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
