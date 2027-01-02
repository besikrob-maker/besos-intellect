#!/usr/bin/env python3
"""Validate a JSON knowledge-base export without third-party dependencies."""
import ipaddress
import json
import math
import socket
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

KINDS = {"claim", "source", "hypothesis", "preference", "decision", "correction", "question"}
STATUSES = {"unverified", "partially_verified", "verified", "disputed", "rejected", "expired"}
PROVENANCE = {"user", "source", "assistant", "import"}
ACTIONS = {"created", "updated", "verified", "disputed", "corrected", "expired"}
RELATION_TYPES = {"supports", "contradicts", "refines", "depends_on", "same_as", "derived_from", "related_to"}
RELATION_STATUSES = {"proposed", "accepted", "rejected", "needs_review"}
REQUIRED = {"id", "schemaVersion", "type", "title", "content", "topics",
            "createdAt", "updatedAt", "status", "provenance"}
OPTIONAL = {"url", "entities", "lastReviewedAt", "confidence", "evidenceIds",
            "relationIds", "relations", "history"}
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


def safe_http_url(value):
    """Accept public HTTP(S) references without embedded credentials or local targets."""
    if not isinstance(value, str):
        return False
    try:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return False
        # Credentials embedded in URLs must never enter portable knowledge exports.
        if parsed.username is not None or parsed.password is not None:
            return False
        if parsed.port not in (None, 80, 443):
            return False
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
            return False
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            # Browsers accept legacy IPv4 forms such as 127.1, integer,
            # octal and hexadecimal hosts. Decode percent escapes before
            # asking inet_aton to recognize those forms as well.
            try:
                address = ipaddress.ip_address(socket.inet_aton(unquote(host)))
            except (OSError, ValueError):
                address = None
        if address is not None and (address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_unspecified):
            return False
        return True
    except ValueError:
        return False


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
    for key, allowed in (("type", KINDS), ("status", STATUSES), ("provenance", PROVENANCE)):
        if not isinstance(r[key], str) or r[key] not in allowed:
            fail(where + "." + key + " has an unsupported value")
    for key, limit in (("title", 300), ("content", 20000)):
        if not isinstance(r[key], str) or not r[key].strip() or len(r[key]) > limit:
            fail(where + "." + key + " is invalid")
    string_list(r["topics"], where + ".topics", 100)
    if "entities" in r:
        string_list(r["entities"], where + ".entities", 200)
    for key in ("evidenceIds", "relationIds"):
        if key in r:
            string_list(r[key], where + "." + key, 2000)
    timestamp(r["createdAt"], where + ".createdAt")
    timestamp(r["updatedAt"], where + ".updatedAt")
    if "lastReviewedAt" in r and r["lastReviewedAt"] is not None:
        timestamp(r["lastReviewedAt"], where + ".lastReviewedAt")
    if "confidence" in r:
        value = r["confidence"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            fail(where + ".confidence must be a finite number between 0 and 1")
    if r["status"] == "verified" and not r.get("evidenceIds"):
        fail(where + " cannot be verified without evidenceIds")
    if r["type"] == "source":
        url = r.get("url")
        if not isinstance(url, str):
            fail(where + " source requires a valid HTTP(S) url")
        if not safe_http_url(url):
            fail(where + " source requires a valid HTTP(S) url (safe public target required)")
    elif "url" in r:
        if not isinstance(r["url"], str):
            fail(where + ".url must be a string")
        if not safe_http_url(r["url"]):
            fail(where + ".url must be a valid HTTP(S) url (safe public target required)")
    if "relations" in r:
        if not isinstance(r["relations"], list):
            fail(where + ".relations must be an array")
        if len(r["relations"]) > 200:
            fail(where + ".relations exceeds 200 items")
        relation_required = {"targetId", "type", "createdAt", "provenance", "status", "reason"}
        relation_allowed = relation_required | {"confidence"}
        for j, relation in enumerate(r["relations"]):
            relation_where = where + ".relations[" + str(j) + "]"
            if not isinstance(relation, dict):
                fail(relation_where + " must be an object")
            missing_relation = relation_required - relation.keys()
            extra_relation = relation.keys() - relation_allowed
            if missing_relation:
                fail(relation_where + " missing fields: " + ", ".join(sorted(missing_relation)))
            if extra_relation:
                fail(relation_where + " has unsupported fields: " + ", ".join(sorted(extra_relation)))
            target = relation["targetId"]
            if not isinstance(target, str) or not target.strip() or len(target) > 128:
                fail(relation_where + ".targetId is invalid")
            if not isinstance(relation["type"], str) or relation["type"] not in RELATION_TYPES:
                fail(relation_where + " has an unsupported relation type")
            timestamp(relation["createdAt"], relation_where + ".createdAt")
            if not isinstance(relation["provenance"], str) or relation["provenance"] not in PROVENANCE:
                fail(relation_where + " has an unsupported provenance")
            if not isinstance(relation["status"], str) or relation["status"] not in RELATION_STATUSES:
                fail(relation_where + " has an unsupported status")
            if not isinstance(relation["reason"], str) or not relation["reason"].strip() or len(relation["reason"]) > 2000:
                fail(relation_where + ".reason is invalid")
            if "confidence" in relation:
                value = relation["confidence"]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
                    fail(relation_where + ".confidence must be a finite number between 0 and 1")
    if "history" in r:
        if not isinstance(r["history"], list):
            fail(where + ".history must be an array")
        for j, event in enumerate(r["history"]):
            event_where = where + ".history[" + str(j) + "]"
            if not isinstance(event, dict) or not {"at", "action", "reason"} <= event.keys():
                fail(event_where + " is incomplete")
            if event.keys() - {"at", "action", "reason", "previousContent"}:
                fail(event_where + " has unsupported fields")
            timestamp(event["at"], event_where + ".at")
            if not isinstance(event["action"], str) or event["action"] not in ACTIONS:
                fail(event_where + " has an unsupported action")
            if not isinstance(event["reason"], str) or not event["reason"].strip() or len(event["reason"]) > 2000:
                fail(event_where + ".reason is invalid")
            if "previousContent" in event and (not isinstance(event["previousContent"], str) or len(event["previousContent"]) > 20000):
                fail(event_where + ".previousContent is invalid")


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
        for relation in record.get("relations", []):
            target = relation["targetId"]
            if target not in ids:
                fail("records[" + str(i) + "].relations references missing id: " + target)
            if target == record["id"]:
                fail("records[" + str(i) + "].relations cannot reference itself")
    print("PASS: " + str(len(records)) + " knowledge record(s); IDs and references are valid.")


if __name__ == "__main__":
    main()
