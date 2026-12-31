const JSON_HEADERS = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };
const MAX_TOPICS = 10;
const MAX_OUTPUT_CHARS = 12000;

function response(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: JSON_HEADERS });
}

function safeModel(value) {
  return typeof value === "string" && /^[a-zA-Z0-9._-]{1,80}$/.test(value) ? value : null;
}

async function readTopics(kv) {
  const raw = await kv.get("research:topics");
  if (!raw) return [];
  let parsed;
  try { parsed = JSON.parse(raw); } catch { throw new Error("topics_invalid_json"); }
  if (!Array.isArray(parsed) || parsed.length > MAX_TOPICS ||
      parsed.some(x => typeof x !== "string" || !x.trim() || x.length > 300)) {
    throw new Error("topics_invalid_shape");
  }
  return parsed.map(x => x.trim());
}

async function runResearch(env, scheduledTime) {
  if (env.RESEARCH_ENABLED !== "true") return { status: "disabled" };
  if (!env.RESEARCH_KV || !env.GEMINI_API_KEY) throw new Error("worker_not_configured");
  const model = safeModel(env.GEMINI_MODEL);
  if (!model) throw new Error("gemini_model_not_configured");

  const day = new Date(scheduledTime).toISOString().slice(0, 10);
  const runKey = `research:run:${day}`;
  if (await env.RESEARCH_KV.get(runKey)) return { status: "already_ran", day };

  const topics = await readTopics(env.RESEARCH_KV);
  if (!topics.length) return { status: "no_topics", day };

  const prompt = [
    "შენ ხარ კვლევითი ანალიტიკოსი. იმუშავე ქართულად.",
    "ქვემოთ მოცემული თემები გააანალიზე მხოლოდ მოდელის ცოდნის საფუძველზე.",
    "არ მოიგონო წყაროები, ბმულები, თარიღები ან ფაქტების გადამოწმება.",
    "ცალ-ცალკე მონიშნე: სავარაუდო ფაქტები, ვარაუდები, უცნობი საკითხები და რა საჭიროებს გარე წყაროთი შემოწმებას.",
    "თუ ინფორმაცია შეიძლება მოძველებული იყოს, პირდაპირ მიუთითე.",
    "თითოეულ თემაზე მოკლედ ჩამოაყალიბე შესაძლო ტენდენცია, რისკი და შესაძლებლობა.",
    "თემები:", ...topics.map((t, i) => `${i + 1}. ${t}`)
  ].join("\n");

  const apiUrl = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`;
  const upstream = await fetch(apiUrl, {
    method: "POST",
    headers: { "content-type": "application/json", "x-goog-api-key": env.GEMINI_API_KEY },
    body: JSON.stringify({
      contents: [{ role: "user", parts: [{ text: prompt }] }],
      generationConfig: { temperature: 0.3, maxOutputTokens: 1800 }
    })
  });

  if (!upstream.ok) {
    const status = upstream.status;
    await env.RESEARCH_KV.put("research:last-status", JSON.stringify({
      status: status === 429 ? "quota_limited" : "upstream_error",
      httpStatus: status, at: new Date(scheduledTime).toISOString()
    }));
    return { status: status === 429 ? "quota_limited" : "upstream_error", httpStatus: status };
  }

  const payload = await upstream.json();
  const text = payload?.candidates?.[0]?.content?.parts
    ?.map(part => typeof part.text === "string" ? part.text : "").join("\n").trim();
  if (!text) throw new Error("empty_model_response");

  const record = {
    generatedAt: new Date(scheduledTime).toISOString(),
    model,
    mode: "model_knowledge_only",
    sourceVerification: "not_performed",
    topics,
    analysis: text.slice(0, MAX_OUTPUT_CHARS)
  };
  await env.RESEARCH_KV.put("research:latest", JSON.stringify(record));
  await env.RESEARCH_KV.put(runKey, "done", { expirationTtl: 60 * 60 * 24 * 3 });
  await env.RESEARCH_KV.put("research:last-status", JSON.stringify({
    status: "success", at: record.generatedAt, model
  }));
  return { status: "success", day };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== "/health" || request.method !== "GET") {
      return response({ error: "not_found" }, 404);
    }
    return response({ status: "ok", mode: "scaffold", researchEnabled: env.RESEARCH_ENABLED === "true" });
  },

  async scheduled(controller, env, ctx) {
    ctx.waitUntil(runResearch(env, controller.scheduledTime).catch(async error => {
      if (env.RESEARCH_KV) {
        await env.RESEARCH_KV.put("research:last-status", JSON.stringify({
          status: "error", code: String(error?.message || "unknown_error").slice(0, 100),
          at: new Date(controller.scheduledTime).toISOString()
        }));
      }
    }));
  }
};

export { runResearch, readTopics, safeModel };
