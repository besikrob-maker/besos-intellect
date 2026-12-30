#!/usr/bin/env python3
"""Regression tests for scripts/validate-knowledge.py."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate-knowledge.py"
NOW = "2026-12-31T00:00:00Z"

def record(record_id="r1", **changes):
    value = {
        "id": record_id, "schemaVersion": 1, "type": "claim",
        "title": "Test claim", "content": "A testable statement.",
        "topics": ["test"], "createdAt": NOW, "updatedAt": NOW,
        "status": "unverified", "provenance": "user"
    }
    value.update(changes)
    return value

class ValidatorTests(unittest.TestCase):
    def run_validator(self, records):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "export.json"
            path.write_text(json.dumps({"records": records}), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(VALIDATOR), str(path)],
                text=True, capture_output=True
            )

    def test_valid_record(self):
        result = self.run_validator([record()])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_duplicate_ids_rejected(self):
        result = self.run_validator([record(), record()])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("duplicate record id", result.stderr)

    def test_missing_relation_rejected(self):
        result = self.run_validator([record(relationIds=["missing"])])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("references missing id", result.stderr)

    def test_verified_without_evidence_rejected(self):
        result = self.run_validator([record(status="verified")])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("without evidenceIds", result.stderr)

    def test_source_requires_http_url(self):
        result = self.run_validator([record(type="source", url="javascript:alert(1)")])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("valid HTTP(S) url", result.stderr)

    def test_valid_source_and_evidence_link(self):
        source = record("s1", type="source", url="https://example.org/source")
        claim = record("c1", status="verified", evidenceIds=["s1"])
        result = self.run_validator([source, claim])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_evidence_cannot_reference_non_source(self):
        claim = record("c1", status="verified", evidenceIds=["c2"])
        other = record("c2")
        result = self.run_validator([claim, other])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must reference source records", result.stderr)

    def test_timezone_required(self):
        result = self.run_validator([record(createdAt="2026-12-31T00:00:00")])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must include a timezone", result.stderr)

    def test_boolean_schema_version_rejected(self):
        result = self.run_validator([record(schemaVersion=True)])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("schemaVersion must be 1", result.stderr)

if __name__ == "__main__":
    unittest.main(verbosity=2)
