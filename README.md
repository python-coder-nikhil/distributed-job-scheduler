# Distributed Job Scheduler

A production-grade, independently developed alternative to Celery + Airflow: a distributed job scheduling platform with a custom scheduling engine, RabbitMQ-based task distribution, distributed Python workers, PostgreSQL persistence, and a React/TypeScript admin dashboard.

> Status: **Phase 7 – Observability (verified)**. All core phases complete: auth + RBAC, jobs/schedules CRUD, scheduler engine with outbox dispatch, distributed workers with retries/DLQ/crash-recovery/cancellation, Prometheus metrics + Grafana dashboards + SSE live updates. See `docs/ARCHITECTURE.md`.

## Architecture (planned)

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

## Roadmap

Phases 1–8 complete. Remaining: Phase 9 production hardening (deployment, secrets management, backup/DR).
