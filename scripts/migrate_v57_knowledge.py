#!/usr/bin/env python3
"""Convert V5.7 local knowledge exports to the normalized v1 format.

The output retains the exact legacy records in legacyBackup so migration is
reversible. No source URL is treated as proof that a claim is true.
"""
import argparse
import ipaddress
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


def parse_time(value, fallback, warnings=None, label="date"):
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is not None:
                return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except ValueError:
            pass
    if value is not None and warnings is not None:
        warnings.append(f"{label}: invalid or timezone-free date replaced with migration timestamp; original retained in legacyBackup")
    return fallback


def slug(value):
    value = re.sub(r"[^A-Za-z0-9_-]+", "-", str(value)).strip("-")
    return (value or "record")[:80]


def unique_id(base, used):
    candidate, n = base, 2
    while candidate in used:
        candidate = f"{base}-{n}"
        n += 1
    used.add(candidate)
    return candidate


def safe_url(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = urlparse(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        # Reject embedded credentials: normalized source records may be exported
        # or shown to AI, so never promote credential-bearing URLs.
        if parsed.username is not None or parsed.password is not None:
            return None
        if parsed.port not in (None, 80, 443):
            return None
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
            return None
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and (
            address.is_private or address.is_loopback or address.is_link_local
            or address.is_reserved or address.is_unspecified
        ):
            return None
        return value.strip()
    except ValueError:
        # Malformed authorities and ports are untrusted legacy input and
        # should be reported, not abort migration.
        return None


def first_nonempty(*values, fallback):
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return fallback


def source_key(value):
    parsed = urlparse(value)
    # Host/scheme are case-insensitive; user-info, path and query are not.
    # Drop fragments so page anchors share one source record.
    user_info = parsed.netloc.rsplit("@", 1)[0] + "@" if "@" in parsed.netloc else ""
    host = parsed.hostname.lower()
    if ":" in host and not host.startswith("["):
        host = "[" + host + "]"
    if parsed.port is not None:
        host += ":" + str(parsed.port)
    return f"{parsed.scheme.lower()}://{user_info}{host}{parsed.path}?{parsed.query}"


def source_id_base(value):
    # IDs must not contain URL paths, query strings or embedded credentials.
    # A host-only base plus a collision suffix keeps IDs useful but non-secret.
    return "src-" + slug(urlparse(value).hostname or "source")


def migrate(payload):
    if isinstance(payload, dict) and payload.get("format") == "besos-ai-backup":
        if "knowledge" not in payload or not isinstance(payload["knowledge"], list):
            raise ValueError("besos-ai-backup must contain a knowledge array")
        legacy = payload["knowledge"]
    else:
        legacy = payload
    if not isinstance(legacy, list):
        raise ValueError("input must be a V5.7 knowledge array or a besos-ai-backup JSON")

    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    used, records, warnings = set(), [], []
    source_ids = {}

    # Build source records first so evidence references are deterministic.
    for index, item in enumerate(legacy):
        if not isinstance(item, dict):
            warnings.append(f"legacy record {index}: skipped non-object entry")
            continue
        evidence_items = item.get("evidence", []) if isinstance(item.get("evidence"), list) else []
        for evidence in evidence_items:
            if not isinstance(evidence, dict):
                continue
            url = safe_url(evidence.get("url"))
            if not url:
                if evidence.get("url"):
                    raw_value = evidence.get("url")
                    try:
                        parsed_raw = urlparse(raw_value.strip()) if isinstance(raw_value, str) else None
                    except ValueError:
                        parsed_raw = None
                    if parsed_raw and (parsed_raw.username is not None or parsed_raw.password is not None):
                        warnings.append(
                            f"legacy record {index}: credential-bearing evidence URL excluded from normalized source; "
                            "the exact original remains in legacyBackup and should be removed before sharing the migration file"
                        )
                    else:
                        warnings.append(f"legacy record {index}: ignored invalid evidence URL")
                continue
            key = source_key(url)
            if key in source_ids:
                continue
            source_id = unique_id(source_id_base(url), used)
            source_ids[key] = source_id
            at = parse_time(evidence.get("checkedAt"), now, warnings, f"legacy record {index} evidence checkedAt")
            records.append({
                "id": source_id, "schemaVersion": 1, "type": "source",
                "title": str(evidence.get("title") or "Imported V5.7 source")[:300],
                "content": "Imported source reference from V5.7. Its URL is retained; support for any claim has not been independently established.",
                "topics": ["imported-source"], "createdAt": at, "updatedAt": at,
                "status": "unverified", "provenance": "import", "url": url,
                "history": [{"at": at, "action": "created", "reason": "Imported from V5.7 evidence link; not independently verified."}]
            })

    for index, item in enumerate(legacy):
        if not isinstance(item, dict):
            continue
        raw_id = str(item.get("id", f"legacy-{index}"))
        record_id = unique_id("v57-" + slug(raw_id), used)
        title = first_nonempty(
            item.get("question"), item.get("content"),
            fallback=f"V5.7 record {index + 1}"
        )[:300]
        content = first_nonempty(
            item.get("content"), item.get("question"),
            fallback="Imported legacy record; original data retained in legacyBackup."
        )
        if len(content) > 20000:
            warnings.append(f"{raw_id}: normalized content limited to 20000 characters; complete original retained in legacyBackup")
        content = content[:20000]
        created = parse_time(item.get("savedAt"), now, warnings, f"legacy record {index} savedAt")
        updated = parse_time(item.get("updatedAt"), created, warnings, f"legacy record {index} updatedAt")
        category = str(item.get("category") or "general").strip()[:100] or "general"
        evidence_ids = []
        evidence_items = item.get("evidence", []) if isinstance(item.get("evidence"), list) else []
        for evidence in evidence_items:
            if isinstance(evidence, dict):
                url = safe_url(evidence.get("url"))
                if url and source_ids[source_key(url)] not in evidence_ids:
                    evidence_ids.append(source_ids[source_key(url)])

        history = []
        revisions = item.get("revisions", []) if isinstance(item.get("revisions"), list) else []
        for revision in revisions:
            if not isinstance(revision, dict):
                continue
            at = parse_time(revision.get("at"), updated, warnings, f"legacy record {index} revision date")
            note = str(revision.get("note") or revision.get("action") or "Imported legacy revision")[:1800]
            event = {"at": at, "action": "corrected" if "შესწორ" in note.lower() else "updated", "reason": note}
            if revision.get("content"):
                event["previousContent"] = str(revision["content"])[:20000]
            history.append(event)
        learning_items = item.get("learning", []) if isinstance(item.get("learning"), list) else []
        for learning in learning_items:
            if not isinstance(learning, dict):
                continue
            at = parse_time(learning.get("at"), updated, warnings, f"legacy record {index} learning date")
            kind = str(learning.get("kind") or "legacy learning")[:100]
            note = str(learning.get("note") or "")[:1800]
            history.append({"at": at, "action": "updated", "reason": f"V5.7 learning event — {kind}: {note}"[:2000]})
        history = sorted(history, key=lambda x: x["at"])
        if len(history) > 100:
            warnings.append(f"{raw_id}: normalized history limited to latest 100 events; complete original retained in legacyBackup")
            history = history[-100:]
        if not history:
            history = [{"at": created, "action": "created", "reason": "Imported from V5.7 local knowledge base; original record retained in legacyBackup."}]

        # Conservative: no legacy trust label proves that evidence supports a claim.
        records.append({
            "id": record_id, "schemaVersion": 1, "type": "claim",
            "title": title, "content": content, "topics": [category],
            "createdAt": created, "updatedAt": updated,
            "status": "unverified", "provenance": "import",
            **({"evidenceIds": evidence_ids} if evidence_ids else {}),
            "history": history
        })
        if item.get("trust") == "გადამოწმებული":
            warnings.append(f"{raw_id}: legacy verified label downgraded to unverified pending claim-level review")
        if item.get("factCheckStatus") and item.get("factCheckStatus") != "done":
            warnings.append(f"{raw_id}: fact-check status retained only in legacyBackup")

    return {
        "format": "besos-knowledge-migration", "version": 1,
        "migratedAt": now, "records": records,
        "migrationReport": {"legacyRecordCount": len(legacy), "normalizedRecordCount": len(records), "warnings": warnings},
        "legacyBackup": legacy
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        result = migrate(payload)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print("FAIL: " + str(exc), file=sys.stderr)
        return 1
    print(f"PASS: {result['migrationReport']['legacyRecordCount']} legacy record(s), {len(result['records'])} normalized record(s), {len(result['migrationReport']['warnings'])} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
