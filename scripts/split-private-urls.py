#!/usr/bin/env python3
"""Move credentials embedded in knowledge-record URLs to a local ignored file."""
import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit


def split_url(value, record_id, location=None):
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("invalid URL authority or port: " + str(exc)) from exc
    if parsed.username is None and parsed.password is None:
        return value, None
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = "[" + host + "]"
    if port is not None:
        host += ":" + str(port)
    clean = urlunsplit((parsed.scheme, host, parsed.path, parsed.query, parsed.fragment))
    secret = {
        "recordId": record_id,
        "username": unquote(parsed.username or ""),
        "password": unquote(parsed.password or "")
    }
    if location:
        secret["location"] = location
    return clean, secret


def sanitize_urls(value, location, record_id, secrets):
    """Recursively sanitize every URL field, including URLs in legacyBackup."""
    if isinstance(value, dict):
        current_id = str(value.get("id", record_id))
        for key, child in list(value.items()):
            child_location = location + "." + str(key)
            if key == "url" and isinstance(child, str):
                clean, secret = split_url(child, current_id, child_location)
                value[key] = clean
                if secret is not None:
                    secrets.append(secret)
            else:
                sanitize_urls(child, child_location, current_id, secrets)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            sanitize_urls(child, f"{location}[{index}]", record_id, secrets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="knowledge export JSON")
    parser.add_argument("output", help="sanitized knowledge export JSON")
    parser.add_argument("--secrets", default="knowledge-private-urls.local.json",
                        help="local secrets file (default: %(default)s)")
    args = parser.parse_args()
    source, output, secrets_path = Path(args.input), Path(args.output), Path(args.secrets)
    if output.resolve() == secrets_path.resolve():
        parser.error("output and secrets paths must be different")
    if output.exists():
        parser.error("sanitized output already exists; choose a new output path")
    if secrets_path.exists():
        parser.error("secrets file already exists; move or back it up manually before exporting")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.error("cannot read input JSON: " + str(exc))
    records = payload.get("records") if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        parser.error("input must be an array or an object with a records array")
    secrets = []
    try:
        if isinstance(payload, dict):
            sanitize_urls(payload, "payload", "", secrets)
        else:
            sanitize_urls(payload, "records", "", secrets)
    except ValueError as exc:
        parser.error("cannot safely process URL: " + str(exc))

    serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if not secrets:
        try:
            fd = os.open(str(output), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(serialized)
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            parser.error("cannot create sanitized output without overwriting: " + str(exc))
        print("No embedded URL credentials found; no secrets file created.")
        return

    # Create the private file first. If anything later fails, remove only the
    # file created by this run so credentials are never silently lost.
    fd = None
    output_fd = None
    created_secrets = False
    created_output = False
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        fd = os.open(str(secrets_path), flags, 0o600)
        created_secrets = True
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = None
            json.dump({"version": 1, "privateUrls": secrets}, handle,
                      ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(secrets_path, 0o600)
        except OSError:
            pass
        output_fd = os.open(str(output), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        created_output = True
        with os.fdopen(output_fd, "w", encoding="utf-8") as handle:
            output_fd = None
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        if fd is not None:
            os.close(fd)
        if output_fd is not None:
            os.close(output_fd)
        if created_secrets:
            try:
                secrets_path.unlink()
            except OSError:
                pass
        if created_output:
            try:
                output.unlink()
            except OSError:
                pass
        parser.error("cannot safely write export files: " + str(exc))

    print("PASS: sanitized " + str(len(secrets)) + " credential-bearing URL(s).")
    print("Private credentials saved locally to " + str(secrets_path) + " (mode 0600).")


if __name__ == "__main__":
    main()
