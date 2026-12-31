# Android HTML app integration plan

## Current app delivery model

The V5.8 candidate is opened directly from a downloaded HTML file in Android Chrome. A local file commonly has an opaque origin (serialized as `null`). It is not equivalent to a stable HTTPS website origin.

## Why CORS is deliberately disabled by default

The Worker currently accepts browser origins only when `APP_ORIGIN` exactly matches the request's `Origin` header. `worker/wrangler.toml` leaves `APP_ORIGIN` empty. This is intentional: guessing the app's future origin or setting it to `null` would weaken the boundary.

Before enabling browser access, choose and verify one of these deployment models:

1. **Keep the HTML local.** The endpoint must remain public research-only and must never expose user profile, chat history, local knowledge-base contents, API keys, or per-user data. A wildcard CORS policy can be considered only for this strictly public data endpoint and only after explicit review.
2. **Host the app on HTTPS.** Configure `APP_ORIGIN` to the exact verified origin (scheme + hostname + optional port), then test from Android Chrome. This permits exact-origin CORS but does not authenticate users.

## Client integration requirements

- Add an optional research status/result panel; do not replace or disrupt existing multi-AI chat, local knowledge base, backup, or API settings.
- Fetch `GET https://<deployed-worker-host>/api/latest` only when the user opens the research panel or explicitly refreshes it; do not poll continuously.
- Use `cache: "no-store"`, a bounded request timeout, and clear Georgian error states for offline, unavailable, and not-yet-run states.
- Display source title, source URL, published date, model, generation time, and the explicit status `feed_metadata_only`.
- Never relabel feed metadata as independently fact-checked evidence.
- Do not send localStorage contents, personal profile, prompts, chat transcripts, or API keys to the Worker.
- Keep the research feature disabled until a real Worker URL and approved browser-origin policy are configured.
- Preserve existing offline behavior: the app must continue to work when the Worker is unreachable.

## Acceptance tests before enabling

1. Local Android file mode behaves safely when CORS is disabled.
2. Hosted mode succeeds only from the exact configured HTTPS origin.
3. An unapproved origin receives no readable response.
4. Worker outage and malformed responses do not break the rest of the app.
5. Existing chat, knowledge-base, export, and restore tests remain unchanged and pass.
6. A source URL is shown as a source link, not as proof that the associated claim is true.

## Deployment status

Not deployed. No Worker URL, Cloudflare KV binding, Gemini secret, app origin, or Android end-to-end test has been configured. This document is an implementation checklist, not a claim of working background research.
