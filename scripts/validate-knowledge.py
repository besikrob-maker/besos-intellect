#!/usr/bin/env python3
"""Validate a JSON knowledge-base export without third-party dependencies."""
import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

KINDS = {"claim", "source", "hypothesis", "preference", "decision", "correction", "question"}
STATUSES = {"unverified", "partially_verified", "verified", "disputed", "rejected", "expired"}
PROVENANCE = {"user", "source", "assistant", "import"}
REQUIRED = {"id", "schemaVersion", "type", "title", "content", "topics",
            "createdAt", "updatedAt", "status", "provenance"}
OPTIONAL = {"url", "entities", "lastReviewedAt", "confidence", "evidenceIds",
            "relationIds", "history"}
ALLOWED = REQUIRED | OPTIONAL

def fail(message):
    raise SystemExit("FAIL: " + message)

def timestamp(value, where):
    if not isinstance(value, str):
        fail(where + " must be an ISO date-time string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        fail(where + " is not a valid ISO date-time")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        fail(where + " must include a timezone")

def string_list(value, where, max_length):
    if not isinstance(value, list):
        fail(where + " must be an array")
    if any(not isinstance(x, str) or not x.strip() or len(x) > max_length for x in value):
        fail(where + " contains an invalid string")
    if len(value) != len(set(value)):
        fail(where + " contains duplicates")

def validate_record(r, index):
    where = "records[" + str(index) + "]"
    if not isinstance(r, dict):
        fail(where + " must be an object")
    missing = REQUIRED - r.keys()
    extra = r.keys() - ALLOWED
    if missing:
        fail(where + " missing fields: " + ", ".join(sorted(missing)))
    if extra:
        fail(where + " has unsupported fields: " + ", ".join(sorted(extra)))
    if not isinstance(r["id"], str) or not r["id"].strip() or len(r["id"]) > 128:
        fail(where + ".id is invalid")
    if type(r["schemaVersion"]) is not int or r["schemaVersion"] != 1:
        fail(where + ".schemaVersion must be 1")
    if r["type"] not in KINDS or r["status"] not in STATUSES or r["provenance"] not in PROVENANCE:
        fail(where + " has an unsupported type, status, or provenance")
    for key, limit in (("title", 300), ("content", 20000)):
        if not isinstance(r[key], str) or not r[key].strip() or len(r[key]) > limit:
            fail(where + "." + key + " is invalid")
    string_list(r["topics"], where + ".topics", 100)
    for key in ("entities", "evidenceIds", "relationIds"):
        if key in r:
            string_list(r[key], where + "." + key, 2000)
    timestamp(r["createdAt"], where + ".createdAt")
    timestamp(r["updatedAt"], where + ".updatedAt")
    if "lastReviewedAt" in r and r["lastReviewedAt"] is not None:
        timestamp(r["lastReviewedAt"], where + ".lastReviewedAt")
    if "confidence" in r and (isinstance(r["confidence"], bool) or
            not isinstance(r["confidence"], (int, float)) or not 0 <= r["confidence"] <= 1):
        fail(where + ".confidence must be between 0 and 1")
    if r["status"] == "verified" and not r.get("evidenceIds"):
        fail(where + " cannot be verified without evidenceIds")
    if r["type"] == "source":
        u = urlparse(r.get("url", ""))
        if u.scheme not in {"http", "https"} or not u.netloc:
            fail(where + " source requires a valid HTTP(S) url")
    if "history" in r:
        if not isinstance(r["history"], list):
            fail(where + ".history must be an array")
        for j, event in enumerate(r["history"]):
            if not isinstance(event, dict) or not {"at", "action", "reason"} <= event.keys():
                fail(where + ".history[" + str(j) + "] is incomplete")
            if event.keys() - {"at", "action", "reason", "previousContent"}:
                fail(where + ".history contains unsupported fields")
            timestamp(event["at"], where + ".history[" + str(j) + "].at")
            if event["action"] not in {"created", "updated", "verified", "disputed", "corrected", "expired"}:
                fail(where + ".history has an unsupported action")
            if not isinstance(event["reason"], str) or not event["reason"].strip():
                fail(where + ".history reason is empty")

def main():
    if len(sys.argv) != 2:
        fail("usage: python scripts/validate-knowledge.py <export.json>")
    path = Path(sys.argv[1])
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail("cannot read valid JSON: " + str(exc))
    records = payload.get("records") if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        fail("input must be an array or an object with a records array")
    ids = {}
    for i, record in enumerate(records):
        validate_record(record, i)
        if record["id"] in ids:
            fail("duplicate record id: " + record["id"])
        ids[record["id"]] = record
    for i, record in enumerate(records):
        for target in record.get("evidenceIds", []):
            if target not in ids:
                fail("records[" + str(i) + "].evidenceIds references missing id: " + target)
            if ids[target]["type"] != "source":
                fail("records[" + str(i) + "].evidenceIds must reference source records: " + target)
        for target in record.get("relationIds", []):
            if target not in ids:
                fail("records[" + str(i) + "].relationIds references missing id: " + target)
    print("PASS: " + str(len(records)) + " knowledge record(s); IDs and references are valid.")

if __name__ == "__main__":
    main()
