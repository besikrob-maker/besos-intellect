import test from "node:test";
import assert from "node:assert/strict";
import { readTopics, runResearch, safeModel } from "../src/index.js";

class MemoryKV {
  data = new Map();
  async get(key) { return this.data.has(key) ? this.data.get(key) : null; }
  async put(key, value) { this.data.set(key, value); }
}

test("model name is constrained", () => {
  assert.equal(safeModel("gemini-2.5-flash"), "gemini-2.5-flash");
  assert.equal(safeModel("../secret"), null);
  assert.equal(safeModel(""), null);
});

test("topic list rejects malformed and oversized input", async () => {
  const kv = new MemoryKV();
  await kv.put("research:topics", "{bad");
  await assert.rejects(readTopics(kv), /topics_invalid_json/);
  await kv.put("research:topics", JSON.stringify(["", "x".repeat(301)]));
  await assert.rejects(readTopics(kv), /topics_invalid_shape/);
  await kv.put("research:topics", JSON.stringify(["AI", "ენერგეტიკა"]));
  assert.deepEqual(await readTopics(kv), ["AI", "ენერგეტიკა"]);
});

test("disabled worker makes no model request", async () => {
  const result = await runResearch({ RESEARCH_ENABLED: "false" }, Date.UTC(2026, 11, 31));
  assert.deepEqual(result, { status: "disabled" });
});

test("quota response does not overwrite last successful result", async () => {
  const kv = new MemoryKV();
  await kv.put("research:topics", JSON.stringify(["AI"]));
  await kv.put("research:latest", "previous-good-result");
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response("quota", { status: 429 });
  try {
    const result = await runResearch({
      RESEARCH_ENABLED: "true", RESEARCH_KV: kv,
      GEMINI_API_KEY: "test-only", GEMINI_MODEL: "gemini-2.5-flash"
    }, Date.UTC(2026, 11, 31));
    assert.equal(result.status, "quota_limited");
    assert.equal(await kv.get("research:latest"), "previous-good-result");
    assert.match(await kv.get("research:last-status"), /quota_limited/);
  } finally { globalThis.fetch = originalFetch; }
});

test("successful run stores provenance and blocks a second same-day run", async () => {
  const kv = new MemoryKV();
  await kv.put("research:topics", JSON.stringify(["AI"]));
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({
    candidates: [{ content: { parts: [{ text: "ანალიზი" }] } }]
  }), { status: 200, headers: { "content-type": "application/json" } });
  try {
    const env = {
      RESEARCH_ENABLED: "true", RESEARCH_KV: kv,
      GEMINI_API_KEY: "test-only", GEMINI_MODEL: "gemini-2.5-flash"
    };
    const time = Date.UTC(2026, 11, 31, 5);
    assert.equal((await runResearch(env, time)).status, "success");
    const record = JSON.parse(await kv.get("research:latest"));
    assert.equal(record.analysis, "ანალიზი");
    assert.equal(record.sourceVerification, "not_performed");
    assert.equal(record.mode, "model_knowledge_only");
    assert.equal((await runResearch(env, time)).status, "already_ran");
  } finally { globalThis.fetch = originalFetch; }
});
