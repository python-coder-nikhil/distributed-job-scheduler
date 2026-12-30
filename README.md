# Distributed Job Scheduler

A production-grade, independently developed alternative to Celery + Airflow: a distributed job scheduling platform with a custom scheduling engine, RabbitMQ-based task distribution, distributed Python workers, PostgreSQL persistence, and a React/TypeScript admin dashboard.

> Status: **complete — all 9 phases delivered and verified**. Auth + RBAC, jobs/schedules CRUD, scheduler engine with outbox dispatch, distributed workers with retries/DLQ/crash-recovery/cancellation, Prometheus metrics + Grafana dashboards + SSE live updates, full test suite (62 pytest + 8 Playwright E2E + load tests), CI pipeline, and production deployment docs. See `docs/ARCHITECTURE.md` and `docs/DEPLOYMENT.md`.

## Screenshots

| Dashboard | Jobs | Executions | Workers |
|---|---|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Jobs](docs/screenshots/jobs.png) | ![Executions](docs/screenshots/executions.png) | ![Workers](docs/screenshots/workers.png) |

| Schedules | Analytics | Queues | Login |
|---|---|---|---|
| ![Schedules](docs/screenshots/schedules.png) | ![Analytics](docs/screenshots/analytics.png) | ![Queues](docs/screenshots/queues.png) | ![Login](docs/screenshots/login.png) |

## Architecture

```
React SPA ──REST──▶ FastAPI ──▶ PostgreSQL
                        │
        Scheduler ──outbox──▶ RabbitMQ ──▶ Workers ──▶ Postgres/Redis
```

- **API service** (FastAPI): auth, jobs, schedules, executions, workers, queues, analytics.
- **Scheduler service**: claims due schedules via `SELECT … FOR UPDATE SKIP LOCKED` (multi-replica safe), writes executions + outbox events transactionally.
- **Worker service**: consumes tasks from RabbitMQ, executes only registry-whitelisted handlers, reports status/heartbeats, honors leases and timeouts.
- **Transactional outbox**: guarantees scheduled executions are never silently lost between DB commit and broker publish.

## Stack

- Backend: Python 3.12, FastAPI, SQLAlchemy 2.0 (async), Alembic, Pydantic v2, aio-pika, asyncpg, structlog, Prometheus client
- Frontend: React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, Zustand, React Hook Form + Zod, Recharts, Framer Motion, Lucide
- Infra: PostgreSQL 16, RabbitMQ 3.13, Redis 7, Prometheus, Grafana (later phases), Docker Compose

## Quick start (Phase 2 foundation)

```bash
cp .env.example .env
docker compose up --build
```

- Frontend (nginx-served production build): http://localhost:3000
- API + OpenAPI docs: http://localhost:8000/api/docs
- RabbitMQ management: http://localhost:15672 (djs/djs)
- Prometheus: http://localhost:9091
- Grafana (admin/admin): http://localhost:3001 — "Distributed Job Scheduler" dashboard pre-provisioned

Local development:

```bash
# backend
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000

# frontend
cd frontend && npm install && npm run dev   # http://localhost:5173, proxies /api → :8000
```

## Project layout

```
backend/app/{api,core,db,models,schemas,repositories,services,scheduler,workers,broker,tasks,monitoring}
frontend/src/{components,pages,layouts,lib,stores,test}
infrastructure/   # prometheus, grafana, nginx (later phases)
docker-compose.yml
```

## Testing

```bash
cd backend && .venv/bin/pytest
cd backend && .venv/bin/ruff check . && .venv/bin/mypy app
cd frontend && npm run typecheck && npm run lint && npm run test && npm run build
cd frontend && npm run test:e2e   # Playwright E2E (needs the stack running)
cd backend && DJS_LOAD_EMAIL=you@example.com DJS_LOAD_PASSWORD=secret \
    .venv/bin/python scripts/load_test.py 50 50   # asyncio load test
DJS_LOAD_EMAIL=you@example.com DJS_LOAD_PASSWORD=secret \
    .venv/bin/locust -f ../load-tests/locustfile.py --headless -u 50 -r 5 -t 60s \
    --host http://localhost:8000   # Locust load test
```

## Production deployment

```bash
cp .env.example .env   # set real secrets — see docs/DEPLOYMENT.md
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

See `docs/DEPLOYMENT.md` for secrets management, TLS, scaling, health checks,
and backup/DR procedures. `docs/SECURITY.md` covers the security review,
`docs/BENCHMARKS.md` the measured load results, and
`docs/PRODUCTION_READINESS.md` the final readiness review.

## Benchmarks (measured, local Docker stack)

`scripts/load_test.py`, 50 concurrent workers × 50 requests (2,500 total)
mixed read/write workload against the compose stack (api + Postgres +
RabbitMQ + worker, single replica each, Apple Silicon laptop):

- **Throughput:** ~158 req/s
- **Latency:** p50 ≈ 233 ms, p95 ≈ 642 ms, p99 ≈ 733 ms
- **Errors:** 0 / 2,500

These are real measured numbers for this environment only — re-run the load
test in your target environment before quoting them.

## Roadmap

All phases complete. See `docs/ARCHITECTURE.md` for the phase-by-phase status
table and known limitations.
