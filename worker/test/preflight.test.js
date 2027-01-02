import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { validateWorkerConfig } from "../scripts/preflight.mjs";

const validConfig = `name = "besos-intellect-research"
main = "src/index.js"
compatibility_date = "2026-12-31"

[[kv_namespaces]]
binding = "RESEARCH_KV"
id = "0123456789abcdef0123456789abcdef"

[vars]
RESEARCH_ENABLED = "false"
ALLOWED_FEED_HOSTS = "news.google.com,export.arxiv.org"
APP_ORIGIN = "https://besikrob-maker.github.io"
GEMINI_MODEL = "gemini-3.5-flash-lite"
`;

test("preflight accepts a complete safe configuration while research remains disabled", () => {
  const result = validateWorkerConfig(validConfig);
  assert.equal(result.ok, true);
  assert.deepEqual(result.errors, []);
  assert.ok(result.warnings.some(x => x.includes("Worker Secret")));
});

test("preflight accepts local file origin only with an explicit warning", () => {
  const result = validateWorkerConfig(validConfig.replace("https://besikrob-maker.github.io", "null"));
  assert.equal(result.ok, true);
  assert.ok(result.warnings.some(x => x.includes("opaque local-file origins")));
});
test("preflight blocks placeholder KV ID and missing app origin", () => {
  const broken = validConfig
    .replace("0123456789abcdef0123456789abcdef", "REPLACE_WITH_KV_NAMESPACE_ID")
    .replace('https://besikrob-maker.github.io', "");
  const result = validateWorkerConfig(broken);
  assert.equal(result.ok, false);
  assert.ok(result.errors.some(x => x.includes("namespace ID")));
  assert.ok(result.errors.some(x => x.includes("APP_ORIGIN")));
});

test("preflight blocks enabling research before configuration review", () => {
  const result = validateWorkerConfig(validConfig.replace('RESEARCH_ENABLED = "false"', 'RESEARCH_ENABLED = "true"'));
  assert.equal(result.ok, false);
  assert.ok(result.errors.some(x => x.includes("RESEARCH_ENABLED=false")));
});

test("preflight rejects malformed hostnames and duplicate allowlist entries", () => {
  for (const hosts of ["*.example.com", "news.google.com/path", "bad host.example", "news.google.com,NEWS.GOOGLE.COM"]) {
    const result = validateWorkerConfig(validConfig.replace("news.google.com,export.arxiv.org", hosts));
    assert.equal(result.ok, false, hosts);
    assert.ok(result.errors.some(x => x.includes("valid hostnames")), hosts);
  }
});

test("preflight rejects impossible calendar dates", () => {
  const result = validateWorkerConfig(validConfig.replace("2026-12-31", "2026-99-99"));
  assert.equal(result.ok, false);
  assert.ok(result.errors.some(x => x.includes("real calendar date")));
});

test("production Worker config matches the GitHub Pages origin", async () => {
  const config = await readFile(new URL("../wrangler.toml", import.meta.url), "utf8");
  assert.match(config, /^APP_ORIGIN = "https:\/\/besikrob-maker\.github\.io"$/m);
});

test("preflight CLI passes the configured local Worker values and warns about unverifiable secrets", () => {
  const workerDir = fileURLToPath(new URL("../", import.meta.url));
  const result = spawnSync(process.execPath, ["scripts/preflight.mjs"], {
    cwd: workerDir,
    encoding: "utf8"
  });
  assert.equal(result.status, 0);
  assert.match(result.stdout, /Worker configuration preflight: PASS/);
  assert.match(result.stderr, /GEMINI_API_KEY and RESEARCH_ACCESS_TOKEN cannot be verified/);
  assert.doesNotMatch(result.stderr, /APP_ORIGIN must be the exact HTTPS origin/);
});
