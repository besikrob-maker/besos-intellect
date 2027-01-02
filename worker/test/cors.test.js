import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";

const base = "https://besos-intelligence.example.workers.dev";
const appOrigin = "null";
const token = "t".repeat(40);

function request(path, method = "GET", origin = appOrigin, authorization) {
  const headers = {};
  if (origin !== undefined) headers.Origin = origin;
  if (authorization) headers.Authorization = authorization;
  return new Request(base + path, { method, headers });
}

test("allowed app origin receives CORS on protected route preflight", async () => {
  const res = await worker.fetch(request("/api/preflight", "OPTIONS"), {
    APP_ORIGIN: appOrigin
  });
  assert.equal(res.status, 204);
  assert.equal(res.headers.get("access-control-allow-origin"), appOrigin);
});

test("allowed app origin receives CORS on method errors", async () => {
  const res = await worker.fetch(request("/api/preflight", "POST"), {
    APP_ORIGIN: appOrigin
  });
  assert.equal(res.status, 405);
  assert.equal(res.headers.get("access-control-allow-origin"), appOrigin);
  assert.deepEqual(await res.json(), { error: "method_not_allowed" });
});

test("allowed app origin receives CORS on missing KV configuration", async () => {
  const res = await worker.fetch(request("/api/preflight"), {
    APP_ORIGIN: appOrigin,
    RESEARCH_ACCESS_TOKEN: token
  });
  assert.equal(res.status, 503);
  assert.equal(res.headers.get("access-control-allow-origin"), appOrigin);
  assert.deepEqual(await res.json(), { error: "storage_not_configured" });
});

test("allowed app origin receives CORS on missing access-token configuration", async () => {
  const res = await worker.fetch(request("/api/preflight"), {
    APP_ORIGIN: appOrigin,
    RESEARCH_KV: { get: async () => null }
  });
  assert.equal(res.status, 503);
  assert.equal(res.headers.get("access-control-allow-origin"), appOrigin);
  assert.deepEqual(await res.json(), { error: "access_not_configured" });
});

test("allowed app origin receives CORS on invalid bearer token", async () => {
  const res = await worker.fetch(request("/api/preflight", "GET", appOrigin, "Bearer wrong"), {
    APP_ORIGIN: appOrigin,
    RESEARCH_KV: { get: async () => null },
    RESEARCH_ACCESS_TOKEN: token
  });
  assert.equal(res.status, 401);
  assert.equal(res.headers.get("access-control-allow-origin"), appOrigin);
  assert.deepEqual(await res.json(), { error: "unauthorized" });
});

test("disallowed origin is rejected without reflecting that origin", async () => {
  const res = await worker.fetch(request("/api/preflight", "GET", "https://example.invalid"), {
    APP_ORIGIN: appOrigin
  });
  assert.equal(res.status, 403);
  assert.equal(res.headers.get("access-control-allow-origin"), null);
});

test("health endpoint keeps CORS for the configured app origin", async () => {
  const res = await worker.fetch(request("/health"), { APP_ORIGIN: appOrigin });
  assert.equal(res.status, 200);
  assert.equal(res.headers.get("access-control-allow-origin"), appOrigin);
});


test("allowed app origin receives CORS when latest KV reads fail", async () => {
  const kv = { get: async () => { throw new Error("private storage detail"); } };
  const res = await worker.fetch(request("/api/latest", "GET", appOrigin, `Bearer ${token}`), {
    APP_ORIGIN: appOrigin,
    RESEARCH_KV: kv,
    RESEARCH_ACCESS_TOKEN: token
  });
  assert.equal(res.status, 503);
  assert.equal(res.headers.get("access-control-allow-origin"), appOrigin);
  assert.deepEqual(await res.json(), { error: "storage_unavailable" });
});

test("browser CORS preflight accepts requested method and authorization header", async () => {
  const preflight = new Request(base + "/api/latest", {
    method: "OPTIONS",
    headers: {
      Origin: appOrigin,
      "Access-Control-Request-Method": "GET",
      "Access-Control-Request-Headers": "authorization"
    }
  });
  const res = await worker.fetch(preflight, { APP_ORIGIN: appOrigin });
  assert.equal(res.status, 204);
  assert.equal(res.headers.get("access-control-allow-origin"), appOrigin);
  assert.match(res.headers.get("access-control-allow-methods") || "", /GET/);
  assert.match(res.headers.get("access-control-allow-headers") || "", /authorization/i);
  assert.match(res.headers.get("vary") || "", /Origin/i);
});
