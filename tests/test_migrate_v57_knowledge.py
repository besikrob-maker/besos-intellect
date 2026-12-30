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

    def test_invalid_url_not_promoted(self):
        legacy = [{"id": 1, "question": "Q", "content": "A", "evidence": [{"url": "javascript:alert(1)"}]}]
        result = m.migrate(legacy)
        self.assertEqual(len(result["records"]), 1)
        self.assertNotIn("evidenceIds", result["records"][0])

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

if __name__ == '__main__':
    unittest.main(verbosity=2)
