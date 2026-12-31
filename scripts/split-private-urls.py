#!/usr/bin/env python3
"""Move credentials embedded in knowledge-record URLs to a local ignored file."""
import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit


def split_url(value, record_id):
    parsed = urlsplit(value)
    if parsed.username is None and parsed.password is None:
        return value, None
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = "[" + host + "]"
    if parsed.port is not None:
        host += ":" + str(parsed.port)
    clean = urlunsplit((parsed.scheme, host, parsed.path, parsed.query, parsed.fragment))
    secret = {
        "recordId": record_id,
        "username": unquote(parsed.username or ""),
        "password": unquote(parsed.password or "")
    }
    return clean, secret


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="knowledge export JSON")
    parser.add_argument("output", help="sanitized knowledge export JSON")
    parser.add_argument("--secrets", default="knowledge-private-urls.local.json",
                        help="local secrets file (default: %(default)s)")
    parser.add_argument("--overwrite-secrets", action="store_true",
                        help="allow replacing an existing secrets file")
    args = parser.parse_args()
    source, output, secrets_path = Path(args.input), Path(args.output), Path(args.secrets)
    if secrets_path.exists() and not args.overwrite_secrets:
        parser.error("secrets file already exists; use --overwrite-secrets only after backing it up")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.error("cannot read input JSON: " + str(exc))
    records = payload.get("records") if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        parser.error("input must be an array or an object with a records array")
    secrets = []
    for index, record in enumerate(records):
        if not isinstance(record, dict) or not isinstance(record.get("url"), str):
            continue
        clean, secret = split_url(record["url"], str(record.get("id", index)))
        record["url"] = clean
        if secret is not None:
            secrets.append(secret)
    if not secrets:
        print("No embedded URL credentials found; no secrets file created.")
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fd = os.open(str(secrets_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"version": 1, "privateUrls": secrets}, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    try:
        os.chmod(secrets_path, 0o600)
    except OSError:
        pass
    print("PASS: sanitized " + str(len(secrets)) + " credential-bearing URL(s).")
    print("Private credentials saved locally to " + str(secrets_path) + " (mode 0600).")


if __name__ == "__main__":
    main()
