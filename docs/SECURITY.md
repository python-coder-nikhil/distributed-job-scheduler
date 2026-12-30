# Security Review

Independent security audit of the Distributed Job Scheduler, performed after
Phases 1–8. All findings below were verified by live probing against the
running compose stack — not just code inspection.

## Scope reviewed

- JWT issuance/validation/refresh, password hashing, RBAC enforcement
- Every API endpoint for auth bypass, injection, and validation gaps
- Task execution sandboxing (worker task registry)
- Secrets handling, CORS, error responses, log hygiene
- Dependency vulnerability posture (pinned dev/prod deps)

## Findings and fixes

| # | Severity | Finding | Resolution |
|---|----------|---------|------------|
| 1 | HIGH | Refresh-token rotation race: two concurrent refreshes could both succeed and leave a stale token valid | `SELECT ... FOR UPDATE` row lock in `auth_service.refresh` before rotation |
| 2 | MEDIUM | `/metrics` endpoint was unauthenticated, exposing internal job/worker topology | Optional `METRICS_TOKEN` bearer auth; Prometheus scrape config documented in `DEPLOYMENT.md` |
| 3 | MEDIUM | Hardcoded personal password in `scripts/load_test.py` | Removed; credentials now from `LOAD_TEST_EMAIL` / `LOAD_TEST_PASSWORD` env vars |
| 4 | LOW | Frontend SSE stream died permanently when the access token expired mid-stream | `refreshAccessToken()` called on reconnect in `lib/events.ts` |

## Verified controls (probed live)

- **AuthN:** 401 without token, 401 with garbage/tampered token, 401 with
  expired token; refresh rotation invalidates the old token.
- **AuthZ:** role checks enforced server-side; non-admin gets 403 on
  admin-only endpoints (users management, settings).
- **Injection:** `?q=` search parameter is parameterized (SQLi payload
  returns empty result set, not an error or data leak); path-traversal
  payloads rejected with 422.
- **Validation:** invalid IDs → 404; malformed bodies → 422; wrong types → 422.
- **Task sandboxing:** workers execute only registered task types
  (`noop`, `sleep`, etc.) from a fixed registry — API users cannot submit
  arbitrary Python code.
- **Secrets:** all credentials via `.env` (gitignored); `.env.example`
  contains placeholders only; no secrets in logs or API responses.
- **Errors:** no stack traces or internals leaked in API error responses.

## Remaining risks (deployment-time, documented not fixed)

- **TLS termination** is expected at a reverse proxy / load balancer —
  the app serves plain HTTP internally. See `DEPLOYMENT.md`.
- **Rate limiting** is not implemented in-app; put an edge rate limiter
  (nginx/Cloudflare) in front for public exposure.
- **No multi-tenancy** — all authenticated users share the job namespace;
  RBAC is role-based, not tenant-isolated.
- **Access-token lifetime** should be shortened for production (default is
  reasonable for dev); refresh tokens are single-use rotated.
- Dependency audit: run `pip-audit` / `npm audit` in CI before releases;
  versions are pinned but the audit was not exhaustive.

## Verdict

No critical or unmitigated high-severity issues remain. The application is
safe to expose behind a TLS-terminating proxy with edge rate limiting.
