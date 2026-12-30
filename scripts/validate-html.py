#!/usr/bin/env python3
"""Dependency-free structural and inline-JavaScript checks for the app HTML."""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HTML_FILE = ROOT / "index.html"

class AppParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.scripts = []
        self._in_script = False
        self._script_parts = []
        self.lang = None
        self.viewport = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.lang = attrs.get("lang")
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "meta" and attrs.get("name", "").lower() == "viewport":
            self.viewport = True
        if tag == "script" and not attrs.get("src"):
            self._in_script = True
            self._script_parts = []

    def handle_data(self, data):
        if self._in_script:
            self._script_parts.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._in_script:
            self.scripts.append("".join(self._script_parts))
            self._in_script = False
            self._script_parts = []

def fail(message):
    raise SystemExit(f"FAIL: {message}")

if not HTML_FILE.is_file():
    fail("index.html is missing")

source = HTML_FILE.read_text(encoding="utf-8")
parser = AppParser()
try:
    parser.feed(source)
    parser.close()
except Exception as exc:
    fail(f"HTML parsing failed: {exc}")

duplicates = sorted(k for k, n in Counter(parser.ids).items() if n > 1)
if duplicates:
    fail("duplicate element IDs: " + ", ".join(duplicates))
if parser.lang != "ka":
    fail("root <html> must declare lang=\"ka\"")
if not parser.viewport:
    fail("mobile viewport meta tag is missing")
if not parser.scripts:
    fail("no inline application script found")

for number, js in enumerate(parser.scripts, 1):
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as temp:
        temp.write(js)
        temp.flush()
        result = subprocess.run(
            ["node", "--check", temp.name],
            text=True,
            capture_output=True,
        )
    if result.returncode:
        fail(f"inline script {number} has invalid JavaScript:\\n{result.stderr}")

print(
    f"PASS: {HTML_FILE.name}; {len(parser.ids)} IDs unique; "
    f"{len(parser.scripts)} inline script(s) parse; Georgian/mobile metadata present."
)
