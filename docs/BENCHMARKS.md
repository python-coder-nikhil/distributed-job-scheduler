# Benchmark Report

All numbers below are **measured**, not estimated. Reproduce with the
commands in each section.

## Environment

- Apple Silicon laptop (Docker Desktop, macOS)
- Compose stack: `api`, `scheduler`, `worker`, `postgres`, `rabbitmq`,
  `redis`, `frontend`, `prometheus`, `grafana` — single replica each
- PostgreSQL 16, RabbitMQ 3.13, Redis 7

## 1. API load test — `backend/scripts/load_test.py`

Command:

```bash
cd backend
.venv/bin/python scripts/load_test.py 50 50   # 50 concurrent × 50 reqs
```

Workload: mixed read/write against the authenticated API (job list,
job detail, executions, login).

| Metric | Value |
|---|---|
| Total requests | 2,500 |
| Concurrent users | 50 |
| Throughput | ~158 req/s |
| Latency p50 | ~233 ms |
| Latency p95 | ~642 ms |
| Latency p99 | ~733 ms |
| Error rate | 0 / 2,500 (0%) |

## 2. API load test — Locust (`load-tests/locustfile.py`)

```bash
locust -f load-tests/locustfile.py --headless -u 50 -r 5 -t 60s \
  --host http://localhost:8000
```

Same class of workload; use for longer soaks and distributed load
generation (Locust supports `--master`/`--worker` modes).

## 3. Scheduler concurrency — live chaos test

20 one-time jobs scheduled simultaneously across **3 scheduler
instances** (2 local `scan_due` loops @1s + 1 docker scheduler @5s):

| Metric | Value |
|---|---|
| Due jobs | 20 |
| Executions created | exactly 20 |
| Duplicate dispatches | 0 |
| Cross-instance claim races | resolved by `SELECT ... FOR UPDATE SKIP LOCKED` |

## 4. Worker scale-out

`docker compose up -d --scale worker=3` → 20 dispatched jobs distributed
across all 3 workers; no hostname/port/identity collisions.

## 5. Failure recovery timings (observed)

| Scenario | Observed behavior |
|---|---|
| Worker killed mid-task (`docker kill`) | Lease expired → `recovery_service` requeued → succeeded on attempt 2 |
| RabbitMQ stopped during dispatch | Outbox event stayed unpublished; on restart it published and the execution succeeded |
| Scheduler SIGTERM | Clean exit between ticks (`scheduler_stopped` logged) |

## Limitations

- Single-replica services; numbers will improve with API/worker replicas.
- Laptop Docker has higher latency than bare-metal/EC2 — treat p95 as an
  upper bound for this hardware.
- Load test hits the API, not the broker hot path; for broker-bound
  throughput, scale workers and measure executions/sec via
  `job_executions` rows over time.
- No long-running soak (>1h) or memory-leak profiling performed.
