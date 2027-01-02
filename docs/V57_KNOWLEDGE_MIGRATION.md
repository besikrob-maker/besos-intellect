# V5.7 knowledge-base compatibility and migration

## Current implementation inspected

The Android HTML application stores knowledge locally in the browser under `besos_ai_knowledge_v1`. The value is a JSON array capped at 500 records. The portable backup uses format `besos-ai-backup`, version 3, and includes the `knowledge` array. API keys are intentionally not restored by the backup importer.

Typical legacy fields are `id`, `sessionId`, `savedAt`, `updatedAt`, `question`, `content`, `category`, `trust`, `reviewStatus`, `source`, `evidence`, `revisions`, `learning`, `factCheckStatus`, and `tokens`. Evidence entries contain `title`, `url`, `checkedAt`, and `method`; revision entries contain `at`, `action`, `note`, `trust`, `reviewStatus`, and `content`; learning entries contain `at`, `kind`, and `note`.

## Reversible migration utility

The first migration utility is `scripts/migrate_v57_knowledge.py`. It accepts either the V5.7 knowledge array or the full version-3 backup JSON and writes a separate JSON file. It does not change browser storage or import anything into the live app.

```bash
python scripts/migrate_v57_knowledge.py v57-backup.json converted-knowledge.json
python scripts/validate-knowledge.py converted-knowledge.json
```

The converted file contains:
- `records`: normalized v1 records.
- `migrationReport`: record counts and warnings.
- `legacyBackup`: an exact copy of the original V5.7 knowledge array for rollback and audit.

A source record is created for each distinct valid HTTP(S) evidence URL. Claims link to those source IDs. URLs are not treated as proof that a claim is correct. Every migrated claim starts as `unverified`, even if V5.7 displayed a verified label; this avoids upgrading trust without claim-level review.

Legacy revision and learning events are transferred into normalized history. If normalized field limits are exceeded, the report warns and the untouched original remains in `legacyBackup`. Invalid or timezone-free dates are replaced in the normalized representation and reported; the original timestamp remains in the legacy copy.

Evidence URL handling is deliberately conservative:
- Malformed URLs, non-standard ports, localhost names, and private/reserved IP targets are skipped as normalized sources and reported; the untouched evidence remains in `legacyBackup`.
- Host and scheme are compared case-insensitively, while case-sensitive URL paths, queries, and embedded user-info are preserved for deduplication. Fragments do not create duplicate source records.
- Generated source IDs use only the host as their base and a collision suffix; URL paths, query parameters, usernames, and passwords are never copied into IDs.
- If credentials are embedded in a URL, run `scripts/split-private-urls.py` before creating a public/shareable export. The utility recursively sanitizes URL fields in both normalized `records` and nested `legacyBackup` evidence, and keeps credentials in a separate ignored local file with their field locations. The original input file is never changed; the portable output contains no embedded URL user-info. The migration itself never deletes or rewrites the original legacy backup.
- Whitespace-only question/content values fall back to the other non-empty field; if both are blank, a safe generic title/content is generated so the normalized record remains valid.

## Mapping and preservation

| V5.7 field | Normalized field | Rule |
|---|---|---|
| `id` | `id` | Converted to a unique string ID. |
| `question` | `title` | Preserved as the title (bounded to schema length). |
| `content` | `content` | Preserved up to schema limit; full original remains in `legacyBackup`. |
| `category` | `topics` | Converted to a one-item topic array. |
| `evidence[]` | source records + `evidenceIds` | One source record per distinct valid HTTP(S) URL. |
| `savedAt`, `updatedAt` | `createdAt`, `updatedAt` | Preserved if timezone-aware; otherwise warning and fallback. |
| `revisions[]`, `learning[]` | `history[]` | Transferred as revision/learning events. |
| Remaining legacy fields | `legacyBackup` | Retained exactly in the reversible original array. |

## Safe migration requirements

1. Export and preserve the original V5.7 JSON backup before conversion.
2. Never overwrite the existing localStorage array during the first migration pass.
3. Convert to a separate file and inspect the migration report.
4. Validate every normalized record and evidence reference before offering import.
5. Keep the original `legacyBackup` until a verified rollback and restore process exists.
6. Do not equate user feedback with model-weight training.

## Current implementation gap

The utility and tests are now in the repository, but they are **not wired into the V5.7 browser application**. No user's local knowledge has been migrated or altered. A later integration must add a preview, validation, explicit confirmation, and rollback before it can write to localStorage.
