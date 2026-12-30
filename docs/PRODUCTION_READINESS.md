# Production-Readiness Review

Final gate review after the full audit (Phases 1–9). Each item was
verified by execution against the running system.

## Checklist

| Requirement | Status | Evidence |
|---|---|---|
| Docker deployment complete | ✅ | `docker compose up -d` → 9 services healthy |
| Production compose override | ✅ | `docker-compose.prod.yml` validated with `config`; unpublished infra ports, `restart: always`, replica defaults |
| Secrets management | ✅ | `.env` gitignored; `.env.example` placeholders; no secrets in code/logs |
| Nginx / TLS | ⚠️ documented | App serves HTTP internally; TLS termination is a deployment concern — see `DEPLOYMENT.md` |
| GitHub Actions CI | ⚠️ written, unrun | `.github/workflows/ci.yml` covers lint/type/test/build/E2E; **has not executed on GitHub runners yet** |
| Documentation | ✅ | `README.md`, `ARCHITECTURE.md`, `DEPLOYMENT.md`, `SECURITY.md`, `BENCHMARKS.md`, ER diagram, API contract |
| Screenshots | ✅ | 14 real captures in `docs/screenshots/` (light + dark + mobile) |
| Benchmark report | ✅ | `docs/BENCHMARKS.md` — measured numbers with repro commands |
| Security review | ✅ | `docs/SECURITY.md` — findings, fixes, remaining risks |
| Production-readiness review | ✅ | this document |
| Identified issues fixed | ✅ | see below |

## Issues found by the audit and fixed

| Severity | Issue | Fix |
|---|---|---|
| CRITICAL | One-time schedules with unmet job dependencies were consumed and disabled — dependent jobs silently never ran | Engine keeps ONCE schedules pending (throttled re-check); verified live |
| HIGH | Job dependencies feature missing end-to-end | Model + cycle-safe service + REST endpoints + UI |
| HIGH | Refresh-token rotation race | Row lock (`SELECT ... FOR UPDATE`) |
| MEDIUM | `worker_heartbeats`/`job_logs` unbounded growth | Pruning in recovery loop |
| MEDIUM | Naive `utcnow` on timestamptz columns | Timezone-aware defaults across models |
| MEDIUM | SSE broker connection churn per snapshot | Single publisher per stream |
| MEDIUM | `/health/ready` ignored Redis; `/metrics` open | Redis in readiness; optional bearer token |
| LOW | Frontend SSE died on token expiry | Token refresh on reconnect |

## Verification evidence

- **Backend:** 71 pytest passed (real Postgres), ruff clean, mypy clean (61 files)
- **Frontend:** typecheck clean, oxlint clean (2 minor warnings), Vitest 4/4, Vite build OK
- **E2E:** Playwright 8/8 against the live stack
- **Migrations:** all revisions upgrade cleanly from an empty database
- **Chaos tests (live):** 3-scheduler claim race (0 duplicates), worker kill → lease recovery → retry success, RabbitMQ outage → outbox held → delivered on restart, 3-worker scale-out
- **UI audit:** 0 JS errors, no horizontal overflow at 1440px and 390px, dark mode verified

## Remaining risks before calling it "production ready"

1. **CI has never run on GitHub** — push and watch the first run; expect
   possible timing fixes in the E2E job.
2. **No TLS / edge rate limiting in-repo** — required for public exposure.
3. **Load numbers are dev-laptop** — re-benchmark on target infra.
4. **No multi-tenancy** — single shared namespace; fine for a portfolio /
   internal tool, not for SaaS multi-customer use.
5. **At-least-once execution** — by design; consumers must be idempotent
   (idempotency keys are implemented).
6. **Frontend unit coverage is thin** (4 Vitest tests) — E2E covers the
   critical paths.

## Verdict

**Staging ready / production candidate.** All in-repo work is complete and
verified. The only unverified component is the CI pipeline itself, which
requires a GitHub push to exercise. With TLS, edge rate limiting, and a
CI green run, this is ready for production deployment.
