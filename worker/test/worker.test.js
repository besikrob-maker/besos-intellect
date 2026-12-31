import test from "node:test";
import assert from "node:assert/strict";
import { readTopics, readFeeds, parseFeed, runResearch, safeModel } from "../src/index.js";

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

test("RSS parser extracts source metadata", () => {
  const xml = '<rss><channel><item><title>AI market</title><link>https://example.org/story</link><pubDate>Tue, 30 Dec 2026 00:00:00 GMT</pubDate><description><![CDATA[Useful &amp; brief]]></description></item></channel></rss>';
  const entries = parseFeed(xml, "https://news.google.com/rss");
  assert.equal(entries.length, 1);
  assert.equal(entries[0].title, "AI market");
  assert.equal(entries[0].url, "https://example.org/story");
  assert.match(entries[0].summary, /Useful/);
});

test("feed URLs require HTTPS and an allowlisted hostname", async () => {
  const kv = new MemoryKV();
  await kv.put("research:feeds", JSON.stringify(["http://news.google.com/rss"]));
  await assert.rejects(readFeeds(kv, "news.google.com"), /feed_host_not_allowed/);
  await kv.put("research:feeds", JSON.stringify(["https://evil.example/rss"]));
  await assert.rejects(readFeeds(kv, "news.google.com"), /feed_host_not_allowed/);
  await kv.put("research:feeds", JSON.stringify(["https://news.google.com:444/rss"]));
  await assert.rejects(readFeeds(kv, "news.google.com"), /feed_host_not_allowed/);
  await kv.put("research:feeds", JSON.stringify(["https://news.google.com/rss"]));
  assert.deepEqual(await readFeeds(kv, "news.google.com"), ["https://news.google.com/rss"]);
});

test("disabled worker makes no model request", async () => {
  const result = await runResearch({ RESEARCH_ENABLED: "false" }, Date.UTC(2026, 11, 31));
  assert.deepEqual(result, { status: "disabled" });
});

test("quota response does not overwrite last successful result", async () => {
  const kv = new MemoryKV();
  await kv.put("research:topics", JSON.stringify(["AI"]));
  await kv.put("research:feeds", JSON.stringify(["https://news.google.com/rss"]));
  await kv.put("research:latest", "previous-good-result");
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async url => String(url).includes("news.google.com")
    ? new Response('<rss><item><title>News</title><link>https://example.org/a</link></item></rss>', { status: 200 })
    : new Response("quota", { status: 429 });
  try {
    const result = await runResearch({
      RESEARCH_ENABLED: "true", RESEARCH_KV: kv,
      GEMINI_API_KEY: "test-only", GEMINI_MODEL: "gemini-2.5-flash",
      ALLOWED_FEED_HOSTS: "news.google.com"
    }, Date.UTC(2026, 11, 31));
    assert.equal(result.status, "quota_limited");
    assert.equal(await kv.get("research:latest"), "previous-good-result");
    assert.match(await kv.get("research:last-status"), /quota_limited/);
  } finally { globalThis.fetch = originalFetch; }
});

test("successful run stores provenance and blocks a second same-day run", async () => {
  const kv = new MemoryKV();
  await kv.put("research:topics", JSON.stringify(["AI"]));
  await kv.put("research:feeds", JSON.stringify(["https://news.google.com/rss"]));
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async url => String(url).includes("news.google.com")
    ? new Response('<rss><item><title>News</title><link>https://example.org/a</link><description>Feed summary</description></item></rss>', { status: 200 })
    : new Response(JSON.stringify({
        candidates: [{ content: { parts: [{ text: "ანალიზი" }] } }]
      }), { status: 200, headers: { "content-type": "application/json" } });
  try {
    const env = {
      RESEARCH_ENABLED: "true", RESEARCH_KV: kv,
      GEMINI_API_KEY: "test-only", GEMINI_MODEL: "gemini-2.5-flash",
      ALLOWED_FEED_HOSTS: "news.google.com"
    };
    const time = Date.UTC(2026, 11, 31, 5);
    assert.equal((await runResearch(env, time)).status, "success");
    const record = JSON.parse(await kv.get("research:latest"));
    assert.equal(record.analysis, "ანალიზი");
    assert.equal(record.sourceVerification, "feed_metadata_only");
    assert.equal(record.mode, "rss_grounded_analysis");
    assert.equal(record.sources.length, 1);
    assert.equal(record.sources[0].url, "https://example.org/a");
    assert.equal((await runResearch(env, time)).status, "already_ran");
  } finally { globalThis.fetch = originalFetch; }
});
