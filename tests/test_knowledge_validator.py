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
            path.write_text(json.dumps({"records": records}, allow_nan=True), encoding="utf-8")
            return subprocess.run([sys.executable, str(VALIDATOR), str(path)], text=True, capture_output=True)

    def assert_clean_failure(self, result, expected):
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(expected, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_valid_record(self):
        result = self.run_validator([record()])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_duplicate_ids_rejected(self):
        self.assert_clean_failure(self.run_validator([record(), record()]), "duplicate record id")

    def test_missing_relation_rejected(self):
        self.assert_clean_failure(self.run_validator([record(relationIds=["missing"])]), "references missing id")

    def test_verified_without_evidence_rejected(self):
        self.assert_clean_failure(self.run_validator([record(status="verified")]), "without evidenceIds")

    def test_source_requires_http_url(self):
        self.assert_clean_failure(self.run_validator([record(type="source", url="javascript:alert(1)")]), "valid HTTP(S) url")

    def test_valid_source_and_evidence_link(self):
        source = record("s1", type="source", url="https://example.org/source")
        claim = record("c1", status="verified", evidenceIds=["s1"])
        result = self.run_validator([source, claim])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_evidence_cannot_reference_non_source(self):
        claim, other = record("c1", status="verified", evidenceIds=["c2"]), record("c2")
        self.assert_clean_failure(self.run_validator([claim, other]), "must reference source records")

    def test_source_url_with_credentials_rejected(self):
        self.assert_clean_failure(
            self.run_validator([record(type="source", url="https://user:pass@example.org/source")]),
            "safe public target required"
        )

    def test_non_source_url_with_credentials_rejected(self):
        self.assert_clean_failure(
            self.run_validator([record(url="https://user:pass@example.org/private-resource")]),
            "safe public target required"
        )

    def test_loopback_source_url_rejected(self):
        self.assert_clean_failure(
            self.run_validator([record(type="source", url="http://127.0.0.1/internal")]),
            "valid HTTP(S) url"
        )

    def test_nonstandard_port_source_url_rejected(self):
        self.assert_clean_failure(
            self.run_validator([record(type="source", url="https://example.org:8443/source")]),
            "valid HTTP(S) url"
        )

    def test_legacy_ipv4_loopback_forms_rejected(self):
        for host in ("127.1", "2130706433", "0x7f000001", "0177.0.0.1", "%31%32%37.0.0.1"):
            with self.subTest(host=host):
                self.assert_clean_failure(
                    self.run_validator([record(type="source", url=f"http://{host}/internal")]),
                    "safe public target required"
                )

    def test_timezone_required(self):
        self.assert_clean_failure(self.run_validator([record(createdAt="2026-12-31T00:00:00")]), "must include a timezone")

    def test_boolean_schema_version_rejected(self):
        self.assert_clean_failure(self.run_validator([record(schemaVersion=True)]), "schemaVersion must be 1")

    def test_array_type_rejected_without_traceback(self):
        self.assert_clean_failure(self.run_validator([record(type=[])]), "type has an unsupported value")

    def test_nan_confidence_rejected(self):
        self.assert_clean_failure(self.run_validator([record(confidence=float("nan"))]), "finite number")

    def test_bad_history_action_rejected_without_traceback(self):
        event = {"at": NOW, "action": [], "reason": "test"}
        self.assert_clean_failure(self.run_validator([record(history=[event])]), "unsupported action")

    def test_non_source_url_rejected(self):
        self.assert_clean_failure(self.run_validator([record(url="javascript:alert(1)")]), "url must be a valid HTTP(S) url")

    def test_valid_typed_relation(self):
        relation = {"targetId": "c2", "type": "supports", "createdAt": NOW,
                    "provenance": "source", "status": "proposed",
                    "reason": "The source provides evidence relevant to the claim.",
                    "confidence": 0.7}
        result = self.run_validator([record("c1", relations=[relation]), record("c2")])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_typed_relation_count_limit_rejected(self):
        relation = {"targetId": "c2", "type": "related_to", "createdAt": NOW,
                    "provenance": "user", "status": "proposed", "reason": "Related."}
        result = self.run_validator([
            record("c1", relations=[relation.copy() for _ in range(201)]),
            record("c2")
        ])
        self.assert_clean_failure(result, "relations exceeds 200 items")

    def test_typed_relation_missing_target_rejected(self):
        relation = {"targetId": "missing", "type": "contradicts", "createdAt": NOW,
                    "provenance": "assistant", "status": "proposed",
                    "reason": "Potential contradiction needs review."}
        self.assert_clean_failure(
            self.run_validator([record("c1", relations=[relation])]),
            "relations references missing id"
        )

    def test_typed_relation_self_reference_rejected(self):
        relation = {"targetId": "c1", "type": "related_to", "createdAt": NOW,
                    "provenance": "user", "status": "accepted",
                    "reason": "Invalid self link."}
        self.assert_clean_failure(
            self.run_validator([record("c1", relations=[relation])]),
            "cannot reference itself"
        )

    def test_typed_relation_unknown_type_rejected(self):
        relation = {"targetId": "c2", "type": "maybe", "createdAt": NOW,
                    "provenance": "assistant", "status": "proposed",
                    "reason": "Unknown relation."}
        self.assert_clean_failure(
            self.run_validator([record("c1", relations=[relation]), record("c2")]),
            "unsupported relation type"
        )

    def test_typed_relation_requires_reason_and_valid_confidence(self):
        relation = {"targetId": "c2", "type": "refines", "createdAt": NOW,
                    "provenance": "assistant", "status": "proposed",
                    "reason": " ", "confidence": 1.2}
        self.assert_clean_failure(
            self.run_validator([record("c1", relations=[relation]), record("c2")]),
            "reason is invalid"
        )

    def test_entity_length_matches_schema_limit(self):
        self.assert_clean_failure(self.run_validator([record(entities=["x" * 201])]), "entities contains an invalid string")

if __name__ == "__main__":
    unittest.main(verbosity=2)
