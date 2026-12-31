import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

function readTomlValue(source, key) {
  const match = source.match(new RegExp("^\\s*" + key + "\\s*=\\s*(.*?)\\s*$", "m"));
  if (!match) return null;
  const raw = match[1];
  if (raw.startsWith('"') && raw.endsWith('"')) return raw.slice(1, -1);
  return raw;
}

function validDate(value) {
  if (!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value)) return false;
  const date = new Date(value + "T00:00:00.000Z");
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

function validHostname(host) {
  if (host.length > 253 || host.length === 0) return false;
  return host.split(".").every(label =>
    label.length >= 1 && label.length <= 63 &&
    /^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/i.test(label)
  );
}

export function validateWorkerConfig(source) {
  const errors = [];
  const warnings = [
    "GEMINI_API_KEY and RESEARCH_ACCESS_TOKEN cannot be verified from this file; confirm both are stored as Worker Secrets.",
    "This check does not deploy the Worker, test live services, or prove Gemini Free Tier quota is available."
  ];

  const name = readTomlValue(source, "name");
  const main = readTomlValue(source, "main");
  const compatibilityDate = readTomlValue(source, "compatibility_date")?.replaceAll('"', "");
  const kvId = readTomlValue(source, "id")?.replaceAll('"', "");
  const researchEnabled = readTomlValue(source, "RESEARCH_ENABLED");
  const appOrigin = readTomlValue(source, "APP_ORIGIN")?.replaceAll('"', "");
  const model = readTomlValue(source, "GEMINI_MODEL")?.replaceAll('"', "");
  const hosts = readTomlValue(source, "ALLOWED_FEED_HOSTS")?.replaceAll('"', "");

  if (!name || !/^[a-z0-9][a-z0-9-]{1,56}$/i.test(name)) {
    errors.push("Worker name is missing or invalid.");
  }
  if (main !== "src/index.js") {
    errors.push("Worker entry point must be src/index.js.");
  }
  if (!validDate(String(compatibilityDate || ""))) {
    errors.push("compatibility_date must be a real calendar date in YYYY-MM-DD format.");
  }
  if (!kvId || !/^[a-f0-9]{32}$/i.test(kvId)) {
    errors.push("RESEARCH_KV namespace ID is missing or still a placeholder.");
  }
  if (researchEnabled !== '"false"' && researchEnabled !== "false") {
    errors.push("Keep RESEARCH_ENABLED=false until the deployment is configured and reviewed.");
  }

  let origin;
  if (appOrigin !== "null") {
    try { origin = new URL(String(appOrigin || "")); } catch {}
    if (!origin || origin.protocol !== "https:" || origin.origin !== appOrigin) {
      errors.push("APP_ORIGIN must be the exact HTTPS origin or the literal null for a local file app.");
    }
  } else {
    warnings.push("APP_ORIGIN=null permits opaque local-file origins; RESEARCH_ACCESS_TOKEN is the actual access control.");
  }
  if (!/^[a-zA-Z0-9._-]{1,80}$/.test(String(model || ""))) {
    errors.push("GEMINI_MODEL is missing or has an invalid format.");
  }

  const allowedHosts = String(hosts || "").split(",").map(x => x.trim()).filter(Boolean);
  if (!allowedHosts.length || allowedHosts.some(host => !validHostname(host)) ||
      new Set(allowedHosts.map(host => host.toLowerCase())).size !== allowedHosts.length) {
    errors.push("ALLOWED_FEED_HOSTS must contain unique, valid hostnames only.");
  }

  return { ok: errors.length === 0, errors, warnings };
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  const configPath = new URL("../wrangler.toml", import.meta.url);
  const source = await readFile(configPath, "utf8");
  const result = validateWorkerConfig(source);
  if (result.ok) {
    console.log("Worker configuration preflight: PASS");
  } else {
    console.error("Worker configuration preflight: BLOCKED");
    for (const error of result.errors) console.error(`- ${error}`);
  }
  for (const warning of result.warnings) console.warn(`WARNING: ${warning}`);
  if (!result.ok) process.exitCode = 1;
}
