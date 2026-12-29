# Architecture

## System overview

```
React SPA ──REST/SSE──▶ FastAPI (api) ──▶ PostgreSQL
                          │
        Scheduler ──outbox──▶ RabbitMQ ──▶ Workers ──▶ Postgres / Redis
              ▲                    │
              └── recovery ◀───────┘
```

- **api** — FastAPI: auth, jobs, schedules, executions, workers, queues, logs, summary, settings.
- **scheduler** — polls due schedules, claims them with `SELECT … FOR UPDATE SKIP LOCKED` (multi-replica safe), writes executions + outbox events transactionally, drains outbox to RabbitMQ with publisher confirms, runs crash-recovery.
- **worker** — consumes `tasks` queue (manual acks, prefetch = concurrency), executes registry-whitelisted handlers, heartbeats, honors leases/cancel flags.
- **postgres** — system of record. **rabbitmq** — task transport + DLQ. **redis** — reserved for rate-limit/cache use.

## Execution lifecycle

```
Job created ──▶ (schedule fires | POST /jobs/{id}/execute)
   │                scheduler: claim due schedule (SKIP LOCKED)
   │                tx: JobExecution(PENDING) + OutboxEvent(task.dispatch)
   ▼
Outbox publisher ──▶ RabbitMQ `tasks` (publisher confirm)
   │                on confirm: execution PENDING/RETRYING → QUEUED
   ▼
Worker: consume → atomic claim (status IN pending/queued/retrying)
   │                → RUNNING, worker_id, attempt+1, lease_expires_at
   ▼
Handler runs (timeout, ~1s cancel poll, lease renewal every lease/3)
   ├── success → SUCCEEDED + result + job_logs
   ├── failure → RETRYING + outbox republish w/ available_at backoff
   │              (delay × 2^(attempt-1), cap max_retry_delay_seconds)
   │            attempts exhausted → FAILED + nack(requeue=False) → tasks.dlq
   ├── cancel  → CANCELLED (queued immediate / running cooperative)
   └── crash   → lease expires → recovery: RETRYING+republish or FAILED
```

## ER diagram (core)

```
users ──< jobs >── job_schedules
            │
            └──< job_executions >── job_logs
            │         │
            │         └──< outbox_events (via execution_id payload)
            │
workers ──< worker_heartbeats
jobs ──< job_dependencies (depends_on_job_id)
```

Tables: `users`, `jobs`, `job_schedules`, `job_executions`, `workers`, `worker_heartbeats`, `job_logs`, `job_dependencies`, `outbox_events`. Unique index on `job_executions.idempotency_key` is the dedup backstop.

## API contract (v1, all under /api/v1)

| Area | Endpoints |
|---|---|
| auth | `POST /auth/register|login|refresh|logout`, `GET /auth/me` |
| jobs | `GET/POST /jobs/` (filters: `q`, `status`, `task_type`, `priority`, `sort`, `order`, `created_after`, `created_before`), `GET/PATCH/DELETE /jobs/{id}`, `POST /jobs/{id}/execute|cancel|pause|resume|retry`, `GET /jobs/{id}/executions|schedules` |
| schedules | `GET/POST /schedules`, `GET/PATCH/DELETE /schedules/{id}` |
| executions | `GET /executions/`, `GET /executions/{id}`, `POST /executions/{id}/cancel` |
| monitoring | `GET /workers/`, `GET /workers/{id}`, `GET /queues/`, `POST /queues/dlq/replay`, `GET /summary`, `GET /logs/` |
| system | `GET /health`, `GET /health/ready`, `GET /settings`, `GET /events` (SSE), `GET /metrics` (Prometheus) |

Conventions: paginated lists → `{data: [...], meta: {page, page_size, total}}`; errors → `{detail}`; RBAC — admin/operator mutate, viewer read-only.

## Distributed-systems challenges addressed

- **Duplicate dispatch** → idempotency keys + atomic worker claim.
- **DB↔broker gap** → transactional outbox + publisher confirms + `available_at` delayed retries.
- **Worker crash** → leases + recovery service (requeue/FAILED), stale-worker marking.
- **Poison messages** → DLX → `tasks.dlq` + replay endpoint.
- **Multi-replica scheduler** → `SKIP LOCKED` claims.
- **At-least-once delivery** → dedup by `execution_id` claim; occasional DLQ duplicates are acked/skipped safely.

## Frontend architecture

React 19 + TS strict, Vite, Tailwind 4 (CSS-var tokens, light/dark), TanStack Query (server state), Zustand (auth/theme), RHF+Zod forms, Axios client with 401→refresh interceptor. Pages: Dashboard, Jobs (+detail/new), Schedules, Executions, Workers, Queues, Logs, Analytics, Health, Settings. SSE stream (`/events`) for live execution updates.

## Roadmap status

| Phase | Status |
|---|---|
| 1 Architecture | ✅ this doc |
| 2 Foundation | ✅ |
| 3 Auth + core APIs | ✅ |
| 4 Scheduler engine | ✅ |
| 5 Workers | ✅ |
| 6 Reliability | ✅ |
| 7 Observability | ✅ Prometheus + Grafana + SSE + notifications |
| 8 Testing/optimization | ✅ 60 pytest + 8 Playwright E2E + load script (2500 req, 0 errors) |
| 9 Deployment/hardening | ⬜ |
