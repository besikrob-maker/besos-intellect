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

export function validateWorkerConfig(source) {
  const errors = [];
  const warnings = [
    "GEMINI_API_KEY cannot be verified from this file; confirm it is stored as a Worker Secret.",
    "This check does not deploy the Worker, test live services, or prove Gemini Free Tier quota is available."
  ];

  const name = readTomlValue(source, "name");
  const main = readTomlValue(source, "main");
  const compatibilityDate = readTomlValue(source, "compatibility_date");
  const kvId = readTomlValue(source, "id");
  const researchEnabled = readTomlValue(source, "RESEARCH_ENABLED");
  const appOrigin = readTomlValue(source, "APP_ORIGIN");
  const model = readTomlValue(source, "GEMINI_MODEL");
  const hosts = readTomlValue(source, "ALLOWED_FEED_HOSTS");

  if (!name) errors.push("Worker name is missing.");
  if (main !== '"src/index.js"' && main !== "src/index.js") errors.push("Worker entry point must be src/index.js.");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(compatibilityDate || "").replaceAll('"', ""))) {
    errors.push("compatibility_date must use YYYY-MM-DD.");
  }
  if (!kvId || !/^[a-f0-9]{32}$/i.test(kvId.replaceAll('"', ""))) {
    errors.push("RESEARCH_KV namespace ID is missing or still a placeholder.");
  }
  if (researchEnabled !== '"false"' && researchEnabled !== "false") {
    errors.push("Keep RESEARCH_ENABLED=false until the deployment is configured and reviewed.");
  }
  let origin;
  try { origin = new URL(String(appOrigin || "").replaceAll('"', "")); } catch {}
  if (!origin || origin.protocol !== "https:" || origin.origin !== String(appOrigin || "").replaceAll('"', "")) {
    errors.push("APP_ORIGIN must be a non-empty HTTPS origin with no path.");
  }
  if (!/^[a-zA-Z0-9._-]{1,80}$/.test(String(model || "").replaceAll('"', ""))) {
    errors.push("GEMINI_MODEL is missing or has an invalid format.");
  }
  const allowedHosts = String(hosts || "").replaceAll('"', "").split(",").map(x => x.trim()).filter(Boolean);
  if (!allowedHosts.length || allowedHosts.some(host => host.includes("/") || host.includes("*") || host.includes(":"))) {
    errors.push("ALLOWED_FEED_HOSTS must contain explicit hostnames only.");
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
