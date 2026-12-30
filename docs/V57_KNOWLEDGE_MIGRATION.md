# V5.7 knowledge-base compatibility and migration

## Current implementation inspected

The Android HTML application currently stores knowledge locally in the browser under the storage key `besos_ai_knowledge_v1`. The value is a JSON array, capped at 500 records. The portable backup uses format `besos-ai-backup`, version 3, and includes the `knowledge` array. API keys are intentionally not restored by the backup importer.

The current record shape is legacy and must not be silently rewritten in place. Typical fields observed in the app:

- `id`, `sessionId`, `savedAt`, `updatedAt`
- `question`, `content`, `category`, `trust`, `reviewStatus`
- `source`, `evidence`, `revisions`, `learning`
- `factCheckStatus`, `tokens`

Evidence entries currently contain `title`, `url`, `checkedAt`, and `method`. Revision entries contain `at`, `action`, `note`, `trust`, `reviewStatus`, and `content`. Learning entries contain `at`, `kind`, and `note`.

## Mapping to the normalized record schema

| V5.7 field | Normalized field | Migration rule |
|---|---|---|
| `id` | `id` | Convert to a stable string; preserve original ID in migration metadata if needed. |
| `question` | `title` | Preserve the question as the record title. |
| `content` | `content` | Preserve verbatim; do not truncate or merge automatically. |
| `category` | `topics` | Convert to a one-item topic array. |
| `trust` | `status` | Map only known labels; unknown labels become `unverified`. |
| `evidence[]` | source records + `evidenceIds` | Create a separate source record per distinct valid HTTP(S) URL, then link the claim to those IDs. |
| `savedAt` | `createdAt` | Use as creation time when valid and timezone-aware; otherwise migration must flag the record. |
| `updatedAt` | `updatedAt` | Preserve when valid and timezone-aware; otherwise flag. |
| `revisions[]` | `history[]` | Preserve each event and its previous content in a reversible migration representation. |
| `learning[]` | migration extension / history | Do not discard user corrections or usefulness feedback; retain in a separate migration field until the normalized schema supports it. |
| `sessionId`, `source`, `factCheckStatus`, `tokens`, `reviewStatus` | migration metadata | Preserve as metadata; do not pretend these fields are normalized evidence. |

## Trust mapping

- `გადამოწმებული` must **not** automatically become `verified`. Existing entries can have links attached without claim-by-claim verification. A record may become `verified` only after a human-reviewed evidence process confirms that the evidence supports the claim.
- `ნაწილობრივ გადამოწმებული` maps to `partially_verified` only when the migration retains the review caveat; otherwise map to `unverified`.
- `ვარაუდი` maps to `hypothesis` type with `unverified` status, unless the content is clearly a different record type.
- `შეუმოწმებელი` and unknown values map to `unverified`.

## Safe migration requirements

1. Export and preserve the original V5.7 JSON backup before conversion.
2. Never overwrite the existing localStorage array during the first migration pass.
3. Produce a separate converted JSON file and a migration report.
4. Keep source URLs as source records; a URL's presence is not proof that it supports the claim.
5. Keep user corrections and learning events; do not treat them as model training.
6. Detect duplicate URLs and IDs deterministically.
7. Validate every converted record and all evidence references before offering import.
8. Provide a rollback path that restores the original backup unchanged.

## Current implementation gap

The normalized JSON schema and validator are a foundation for future portability and integrity checks. They are **not yet wired into the V5.7 browser application**, and no automatic migration has been performed. The application remains on its existing local format until a tested, reversible migration is implemented.
