# Android HTML app integration plan

## Current app delivery model

The complete V6.0 app is synchronized to GitHub's `main/index.html`. The latest duplicate-backup-ID fix is merged in PR #40, and the Cloudflare Workers production build for commit `7c167fe22c5f9876372d0bfb986a04092c9aa4ce` completed successfully. This confirms the build, not a verified public app URL or a live research Worker. The user also has a downloadable HTML delivery path; Android Chrome end-to-end testing remains outstanding.

A local `file://` document has an opaque browser origin (commonly serialized as `null`). It is not a stable HTTPS origin and must not be added as an allowed Worker origin.

## CORS and origin policy

The Worker accepts browser requests only when the request's `Origin` exactly matches the configured `APP_ORIGIN`. The current configuration intentionally leaves `APP_ORIGIN` empty. The Worker rejects opaque `Origin: null` and any unapproved browser origin.

Do not solve local-file integration by enabling wildcard CORS or allowing the literal `null` origin. CORS is not authentication, and an unrestricted policy would make the public research endpoint readable from arbitrary websites. The endpoint is limited to public, non-personal research data.

Preferred deployment model:

1. Safely synchronize the complete, validated app to the repository without losing the existing prototype or backup.
2. Host the complete app over HTTPS.
3. Verify the exact deployed origin (scheme, hostname, and optional port).
4. Set `APP_ORIGIN` to that exact origin and keep research disabled during the first deployment.
5. Test the Worker from Android Chrome and confirm an unapproved origin is rejected.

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

Research Worker is not confirmed deployed/configured. The repository still has a placeholder KV namespace ID, no verified `GEMINI_API_KEY` Worker Secret, and an empty `APP_ORIGIN`. The app's public HTTPS origin is not yet confirmed, and Android Chrome end-to-end testing remains outstanding. The successful app production build does not mean scheduled research is running. This document is an implementation checklist, not a claim of working background research.
