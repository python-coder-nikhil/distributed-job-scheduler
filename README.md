# Distributed Job Scheduler

A production-grade distributed job scheduling platform — an independently
built alternative to Celery + Airflow. Schedule one-off and recurring jobs,
dispatch them reliably through RabbitMQ to a pool of Python workers, and
monitor everything from a React dashboard.

**Try it:** `docker compose up --build` → http://localhost:3000
(Register the first account — it becomes the admin.)

## Why this project

Most job schedulers either hide their internals or lean on a framework.
This one implements the hard parts from scratch and proves they work:

- **Distributed scheduling** — multiple scheduler replicas race safely using
  `SELECT … FOR UPDATE SKIP LOCKED`; no duplicate dispatch, no lost schedules.
- **Transactional outbox** — executions and broker messages commit atomically;
  a crashed publisher can never strand a job between "scheduled" and "queued".
- **At-least-once delivery + idempotency** — workers may see a task twice;
  idempotency keys make replays safe.
- **Crash recovery** — heartbeats + lease expiry requeue abandoned work
  automatically (verified by killing a worker mid-task).
- **Job dependencies** — jobs can wait on other jobs, with cycle prevention.

## Screenshots

| Dashboard | Jobs | Executions | Workers |
|---|---|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Jobs](docs/screenshots/jobs.png) | ![Executions](docs/screenshots/executions.png) | ![Workers](docs/screenshots/workers.png) |

| Schedules | Analytics | Queues | Login |
|---|---|---|---|
| ![Schedules](docs/screenshots/schedules.png) | ![Analytics](docs/screenshots/analytics.png) | ![Queues](docs/screenshots/queues.png) | ![Login](docs/screenshots/login.png) |

Dark mode and mobile layouts included — see `docs/screenshots/`.

## Architecture

```
React SPA ──REST──▶ FastAPI ──▶ PostgreSQL
                        │            ▲
        Scheduler ──outbox──▶ RabbitMQ ──▶ Workers ──┘
```

- **API** (FastAPI): JWT auth + RBAC, jobs/schedules/executions/dependencies,
  workers, queues, analytics, SSE live updates.
- **Scheduler**: claims due schedules with row-level locks, writes execution +
  outbox event in one transaction, bounded catch-up after downtime.
- **Workers**: consume from RabbitMQ, run only registry-whitelisted task
  handlers, honor leases/timeouts, report heartbeats.
- **Outbox publisher**: drains unpublished events to the broker with confirms.

## Tech stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2, aio-pika, asyncpg, structlog, Prometheus client |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, Zustand, React Hook Form + Zod, Recharts |
| Data/infra | PostgreSQL 16, RabbitMQ 3.13, Redis 7, Prometheus, Grafana, Docker Compose |

## Quick start

```bash
cp .env.example .env
docker compose up --build
```

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| API + OpenAPI docs | http://localhost:8000/api/docs |
| RabbitMQ management | http://localhost:15672 (`djs`/`djs`) |
| Prometheus | http://localhost:9091 |
| Grafana (`admin`/`admin`) | http://localhost:3001 |

The **first registered account becomes admin**; later accounts are viewers.

Local development (without Docker for app code):

```bash
# backend
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000

# frontend (proxies /api → :8000)
cd frontend && npm install && npm run dev   # http://localhost:5173
```

For production deployment, TLS, scaling, and backups see
`docs/DEPLOYMENT.md`; the readiness review is in
`docs/PRODUCTION_READINESS.md`.

## Verified reliability (not just unit tests)

Tested against the live compose stack — see `docs/BENCHMARKS.md`:

- 20 due jobs claimed by **3 racing scheduler instances** → exactly 20
  executions, zero duplicates.
- Worker `docker kill` mid-task → lease expiry → automatic requeue → success
  on attempt 2.
- RabbitMQ stopped during dispatch → outbox event held → published and
  executed on restart.
- `--scale worker=3` → executions distributed across all workers.

## Testing

```bash
# Backend — 71 tests (unit + integration, real Postgres)
cd backend && TEST_DATABASE_URL=postgresql+asyncpg://djs:djs@localhost:5432/djs_test \
    .venv/bin/pytest
cd backend && .venv/bin/ruff check . && .venv/bin/mypy app

# Frontend — typecheck, lint, 4 Vitest tests, production build
cd frontend && npm run typecheck && npm run lint && npm run test && npm run build

# E2E — 8 Playwright tests (needs the stack running)
cd frontend && npx playwright test

# Load — asyncio script or Locust (see docs/BENCHMARKS.md)
cd backend && DJS_LOAD_EMAIL=you@example.com DJS_LOAD_PASSWORD=secret \
    .venv/bin/python scripts/load_test.py 50 50
```

## Documentation

| Doc | Contents |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | ER diagram, API contract, execution lifecycle, phase status |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Prod compose, secrets, TLS, scaling, backup/DR |
| [SECURITY.md](docs/SECURITY.md) | Security review: findings, fixes, remaining risks |
| [BENCHMARKS.md](docs/BENCHMARKS.md) | Measured load + chaos-test results with repro commands |
| [PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md) | Final gate review and honest verdict |

## Honest status

Staging-ready / production candidate. All core distributed-systems
guarantees are verified by execution. Remaining gaps are deployment-time
concerns (TLS termination, edge rate limiting) and a CI pipeline that has
been written but not yet exercised on GitHub runners — see
`docs/PRODUCTION_READINESS.md`.

## License

MIT — see [LICENSE](LICENSE).
