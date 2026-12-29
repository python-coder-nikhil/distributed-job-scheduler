# Production Deployment Guide

## Topology

```
                    ┌─────────────┐
        users ──────▶│  frontend   │  nginx: SPA + /api reverse proxy (port 80)
                    │  (React)    │
                    └──────┬──────┘
                           │ /api/*
                    ┌──────▼──────┐      ┌────────────┐
                    │     api     │─────▶│ PostgreSQL │
                    │  (FastAPI)  │      └────────────┘
                    └──────┬──────┘      ┌────────────┐
                           │             │  RabbitMQ  │
              ┌────────────┼────────────▶│  + Redis   │
              │            │             └─────┬──────┘
     ┌────────▼───┐ ┌──────▼──────┐           │
     │ scheduler  │ │   worker    │◀──────────┘  (replicas scale independently)
     │ (×2 safe)  │ │  (×N safe)  │
     └────────────┘ └─────────────┘
```

## Deploy

```bash
cp .env.example .env   # then EDIT every secret — see below
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

`docker-compose.prod.yml` differences vs dev:

- Postgres/RabbitMQ/Redis ports are **not** published — internal network only.
- API binds to `127.0.0.1:8000`; frontend serves everything on port 80.
- Prometheus/Grafana bind to localhost only.
- `scheduler` and `worker` default to 2 replicas; scale workers with
  `--scale worker=N` or `deploy.replicas`.
- Modest memory limits per service.

## Secrets management

Never commit `.env`. Required production values:

| Variable | Notes |
|---|---|
| `SECRET_KEY` | `openssl rand -hex 32` — signs JWTs; rotating invalidates sessions |
| `POSTGRES_PASSWORD` / `RABBITMQ_PASSWORD` | strong random |
| `GRAFANA_PASSWORD` | strong random |
| `CORS_ORIGINS` | exact origins only, e.g. `https://jobs.example.com` |

For hosted environments prefer Docker secrets or your orchestrator's secret
store mounted as env vars — the app reads everything from the environment.

## Health checks & graceful shutdown

- `GET /api/v1/health` — liveness; `GET /api/v1/health/ready` — readiness
  (DB + broker reachable). Use `/ready` for load-balancer health checks.
- Postgres/RabbitMQ/Redis containers have Docker healthchecks; `api`,
  `scheduler`, `worker` use `restart: always`.
- Worker handles SIGTERM: stops consuming, marks itself OFFLINE, closes the
  broker connection. In-flight executions rely on leases — the recovery
  service requeues them after `EXECUTION_LEASE_SECONDS`.
- Scheduler handles SIGTERM: finishes the current tick, closes the publisher,
  exits between polls.

## Scaling

```bash
docker compose up -d --scale worker=5      # more consumers
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --scale scheduler=2
```

- **Workers** are fully stateless and safe to scale — the atomic execution
  claim (`UPDATE … WHERE status IN (…)`) prevents double-execution.
- **Schedulers** are multi-replica safe via `SELECT … FOR UPDATE SKIP LOCKED`.
- Scale the API behind the nginx/frontend proxy or a real LB.

## Backup & disaster recovery

PostgreSQL is the system of record; RabbitMQ holds only in-flight messages
(republished from the outbox after restart).

```bash
# Backup
docker compose exec postgres pg_dump -U djs djs | gzip > backup-$(date +%F).sql.gz

# Restore
gunzip -c backup-YYYY-MM-DD.sql.gz | docker compose exec -T postgres psql -U djs djs
```

Recommended: nightly `pg_dump` to object storage + WAL archiving
(`archive_command` / managed Postgres PITR) for production. RabbitMQ data is
durable but expendable — anything unpublished is still safe in
`outbox_events` and will be republished on recovery.

## Monitoring

- Prometheus scrapes `/api/v1/metrics` (bind `127.0.0.1:9090` in prod).
- Grafana dashboards are pre-provisioned (`infrastructure/grafana/`).
- Structured JSON logs via stdout — ship with your log aggregator.
- Worker heartbeats land in `worker_heartbeats`; stale workers are marked
  automatically by the recovery loop.

## TLS

The bundled nginx config serves plain HTTP. In production terminate TLS at a
load balancer (ALB/Cloudflare/nginx ingress) or add a `listen 443 ssl` server
block with certificates to `frontend/nginx.conf`.
