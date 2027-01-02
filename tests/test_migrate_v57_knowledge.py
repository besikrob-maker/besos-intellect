import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('migrate_v57', ROOT / 'scripts' / 'migrate_v57_knowledge.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class MigrationTests(unittest.TestCase):
    def test_backup_shape_and_lossless_legacy_copy(self):
        legacy = [{"id": 1, "question": "Q", "content": "A", "savedAt": "2026-01-01T00:00:00Z", "evidence": []}]
        result = m.migrate({"format": "besos-ai-backup", "version": 3, "knowledge": legacy})
        self.assertEqual(result["legacyBackup"], legacy)
        self.assertEqual(result["migrationReport"]["legacyRecordCount"], 1)

    def test_evidence_creates_source_and_link(self):
        legacy = [{"id": 1, "question": "Q", "content": "A", "savedAt": "2026-01-01T00:00:00Z", "evidence": [{"title": "S", "url": "https://example.org/x"}]}]
        records = m.migrate(legacy)["records"]
        source = next(x for x in records if x["type"] == "source")
        claim = next(x for x in records if x["type"] == "claim")
        self.assertEqual(claim["evidenceIds"], [source["id"]])
        self.assertEqual(claim["status"], "unverified")


    def test_source_deduplication_preserves_case_sensitive_paths(self):
        legacy = [{"id": 1, "question": "Q1", "content": "A1", "evidence": [
            {"title": "Upper", "url": "https://EXAMPLE.org/Source"},
            {"title": "Lower", "url": "https://example.org/source"},
            {"title": "Anchor", "url": "https://example.org/Source#section"}
        ]}]
        result = m.migrate(legacy)
        sources = [x for x in result["records"] if x["type"] == "source"]
        claim = next(x for x in result["records"] if x["type"] == "claim")
        self.assertEqual(len(sources), 2)
        self.assertEqual(len(claim["evidenceIds"]), 2)

    def test_whitespace_question_falls_back_to_content_for_title(self):
        result = m.migrate([{"id": "blank-question", "question": "   ",
                             "content": "Actual content"}])
        claim = next(x for x in result["records"] if x["type"] == "claim")
        self.assertEqual(claim["title"], "Actual content")
        self.assertEqual(claim["content"], "Actual content")

    def test_whitespace_content_falls_back_to_question(self):
        result = m.migrate([{"id": "blank-content", "question": "Actual question",
                             "content": "   "}])
        claim = next(x for x in result["records"] if x["type"] == "claim")
        self.assertEqual(claim["title"], "Actual question")
        self.assertEqual(claim["content"], "Actual question")

    def test_malformed_authority_url_is_reported_not_crashing_migration(self):
        result = m.migrate([{"id": "bad-url", "question": "Q", "content": "A",
                             "evidence": [{"url": "https://[broken"}]}])
        self.assertEqual(len(result["records"]), 1)
        self.assertTrue(any("ignored invalid evidence URL" in warning
                            for warning in result["migrationReport"]["warnings"]))

    def test_credential_urls_are_rejected_from_normalized_sources(self):
        legacy = [{"id": "private-source", "question": "Q", "content": "A", "evidence": [
            {"url": "https://Alice:TopSecret@example.org/private/path?token=QuerySecret"}
        ]}]
        result = m.migrate(legacy)
        sources = [x for x in result["records"] if x["type"] == "source"]
        self.assertEqual(sources, [])
        claim = next(x for x in result["records"] if x["type"] == "claim")
        self.assertNotIn("evidenceIds", claim)
        self.assertTrue(any("credential-bearing evidence URL excluded" in warning
                            and "remains in legacyBackup" in warning
                            for warning in result["migrationReport"]["warnings"]))
        # The reversible legacy backup is intentionally byte-for-byte data-preserving.
        self.assertEqual(result["legacyBackup"], legacy)

    def test_empty_userinfo_url_is_rejected_from_normalized_sources(self):
        legacy = [{"id": "empty-userinfo", "question": "Q", "content": "A",
                   "evidence": [{"url": "https://@example.org/private"}]}]
        result = m.migrate(legacy)
        sources = [x for x in result["records"] if x["type"] == "source"]
        self.assertEqual(sources, [])
        self.assertTrue(any("credential-bearing evidence URL excluded" in warning
                            for warning in result["migrationReport"]["warnings"]))

    def test_private_and_local_evidence_urls_are_not_migrated(self):
        result = m.migrate([{"id": "private-targets", "question": "Q", "content": "A",
                             "evidence": [
                                 {"url": "http://127.0.0.1/internal"},
                                 {"url": "http://localhost/private"},
                                 {"url": "https://service.local/source"}
                             ]}])
        self.assertEqual(len(result["records"]), 1)
        self.assertTrue(any("ignored invalid evidence URL" in warning
                            for warning in result["migrationReport"]["warnings"]))

    def test_invalid_url_not_promoted(self):
        legacy = [{"id": 1, "question": "Q", "content": "A", "evidence": [{"url": "javascript:alert(1)"}]}]
        result = m.migrate(legacy)
        self.assertEqual(len(result["records"]), 1)
        self.assertNotIn("evidenceIds", result["records"][0])

    def test_legacy_verified_label_is_downgraded_and_reported(self):
        legacy = [{"id": "trusted-1", "question": "Q", "content": "A",
                   "trust": "გადამოწმებული",
                   "evidence": [{"title": "Source", "url": "https://example.org/source"}]}]
        result = m.migrate(legacy)
        claim = next(x for x in result["records"] if x["type"] == "claim")
        self.assertEqual(claim["status"], "unverified")
        self.assertTrue(any("downgraded to unverified" in warning
                            for warning in result["migrationReport"]["warnings"]))
        self.assertEqual(result["legacyBackup"], legacy)

    def test_revisions_and_learning_retained_in_history(self):
        legacy = [{"id": 1, "question": "Q", "content": "A", "revisions": [{"at": "2026-01-01T00:00:00Z", "note": "fix", "content": "old"}], "learning": [{"at": "2026-01-02T00:00:00Z", "kind": "user correction", "note": "new"}]}]
        record = m.migrate(legacy)["records"][0]
        self.assertEqual(len(record["history"]), 2)
        self.assertIn("V5.7 learning event", record["history"][1]["reason"])

    def test_bad_dates_become_timezone_aware(self):
        legacy = [{"id": 1, "question": "Q", "content": "A", "savedAt": "bad-date"}]
        record = m.migrate(legacy)["records"][0]
        self.assertTrue(record["createdAt"].endswith("Z"))

    def test_invalid_date_is_reported(self):
        result = m.migrate([{"id": 1, "question": "Q", "content": "A", "savedAt": "bad-date"}])
        self.assertTrue(any("savedAt" in w for w in result["migrationReport"]["warnings"]))

    def test_duplicate_ids_are_made_unique(self):
        legacy = [{"id": 1, "question": "Q1", "content": "A1"}, {"id": 1, "question": "Q2", "content": "A2"}]
        records = m.migrate(legacy)["records"]
        self.assertEqual(len({x["id"] for x in records}), 2)

    def test_backup_missing_knowledge_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must contain a knowledge array"):
            m.migrate({"format": "besos-ai-backup", "version": 3})

    def test_backup_non_array_knowledge_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must contain a knowledge array"):
            m.migrate({"format": "besos-ai-backup", "version": 3, "knowledge": {}})

    def test_migrated_records_pass_repository_validator(self):
        import json, subprocess, sys, tempfile
        legacy = [{"id": "claim-1", "question": "Question", "content": "Answer",
                   "savedAt": "2026-01-01T00:00:00Z",
                   "evidence": [{"title": "Source", "url": "https://example.org/evidence"}],
                   "revisions": [{"at": "2026-01-02T00:00:00Z", "note": "Updated", "content": "Old answer"}],
                   "learning": [{"at": "2026-01-03T00:00:00Z", "kind": "correction", "note": "Corrected"}]}]
        migrated = m.migrate(legacy)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "converted.json"
            path.write_text(json.dumps(migrated, ensure_ascii=False), encoding="utf-8")
            result = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate-knowledge.py"), str(path)], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS:", result.stdout)

if __name__ == '__main__':
    unittest.main(verbosity=2)
