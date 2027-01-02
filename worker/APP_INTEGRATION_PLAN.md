# Android HTML app integration plan

## Current app delivery model

The complete V6.0 app is synchronized to GitHub's `main/index.html`. The latest duplicate-backup-ID fix is merged in PR #40, and the Cloudflare Workers production build for commit `7c167fe22c5f9876372d0bfb986a04092c9aa4ce` completed successfully. This confirms the build, not a verified public app URL or a live research Worker. The user also has a downloadable HTML delivery path; Android Chrome end-to-end testing remains outstanding.

A local `file://` document has an opaque browser origin (commonly serialized as `null`). The current Worker implementation can explicitly allow `APP_ORIGIN = "null"` for this mode, but that is not an identity boundary: `/api/latest` must remain protected by `RESEARCH_ACCESS_TOKEN`. A hosted HTTPS app should instead use its exact HTTPS origin.

## CORS and origin policy

The Worker accepts browser requests only when the request's `Origin` exactly matches the configured `APP_ORIGIN`. For the currently used Android local-file app, configure `APP_ORIGIN = "null"`; the browser's opaque origin is then allowed for CORS, while the bearer token remains the actual access control. Never use wildcard CORS. Any ordinary non-null origin must exactly match the configured value.

Preferred deployment model:

1. Keep the Android local-file mode working with `APP_ORIGIN = "null"` and a strong `RESEARCH_ACCESS_TOKEN`, or host the app over HTTPS.
2. If hosted over HTTPS, set `APP_ORIGIN` to that exact origin (scheme, hostname, and optional port).
3. Keep research disabled during first deployment and configuration checks.
4. Test the Worker from Android Chrome and confirm that the app can read `/api/latest` only when it supplies the bearer token.

## Client integration requirements

- Add an optional research status/result panel; do not replace or disrupt existing multi-AI chat, local knowledge base, backup, or API settings.
- Fetch `GET https://<deployed-worker-host>/api/latest` only when the user opens the research panel or explicitly refreshes it; do not poll continuously.
- Use `cache: "no-store"`, a bounded request timeout, and clear Georgian error states for offline, unavailable, and not-yet-run states.
- Display source title, source URL, published date, model, generation time, and the explicit status `feed_metadata_only`.
- Never relabel feed metadata as independently fact-checked evidence.
- Do not send localStorage contents, personal profile, prompts, chat transcripts, or API keys to the Worker.
- Keep the research feature disabled in the app until a real Worker URL and approved browser-origin policy are configured.
- Preserve existing offline behavior: the app must continue to work when the Worker is unreachable.

## Acceptance tests before enabling

1. Local Android file mode remains usable when the Worker is unreachable or rejects the opaque origin.
2. Hosted mode succeeds only from the exact configured HTTPS origin.
3. An unapproved origin, including `Origin: null`, receives no readable response.
4. Worker outage and malformed responses do not break the rest of the app.
5. Existing chat, knowledge-base, export, and restore tests remain unchanged and pass.
6. A source URL is shown as a source link, not as proof that the associated claim is true.

## Deployment status

Repository configuration currently contains a 32-character KV namespace ID and `APP_ORIGIN = "null"` in `worker/wrangler.toml`, with `RESEARCH_ENABLED = "false"`. The file contents alone do not prove that the KV namespace exists or is bound in the live Cloudflare environment, and they cannot verify either Worker Secret. Earlier deployment notes mention an initial Worker deployment, but the currently deployed code version and its live configuration have not been verified in this workflow. Treat live deployment/configuration as **unverified**, not as confirmed absent or confirmed working.

The public HTTPS app origin is not needed for the currently documented local `file://` mode; if the app is hosted over HTTPS, configure its exact origin instead of `"null"`. Android Chrome end-to-end testing remains outstanding. A successful app production build or passing CI does not prove that scheduled research is running. This document is an implementation checklist, not a claim of working background research.
