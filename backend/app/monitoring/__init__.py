"""Prometheus metrics.

Gauges are computed at scrape time from Postgres/RabbitMQ so they stay
accurate across api replicas and worker processes. HTTP request counters
are in-process (per-replica, standard for Prometheus).
"""

from datetime import UTC, datetime, timedelta

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
from sqlalchemy import func, select

from app.broker.publisher import TASKS_QUEUE, BrokerPublisher
from app.broker.topology import DLQ_QUEUE
from app.db.session import SessionLocal
from app.models.enums import ExecutionStatus, WorkerStatus
from app.models.execution import JobExecution
from app.models.job import Job
from app.models.outbox import OutboxEvent
from app.models.worker import Worker

http_requests_total = Counter(
    "djs_http_requests_total",
    "HTTP requests handled by the API",
    ["method", "route", "status"],
)

executions = Gauge("djs_executions", "Executions by current status", ["status"])
jobs = Gauge("djs_jobs", "Jobs by status", ["status"])
workers_online = Gauge("djs_workers_online", "Workers currently online/busy")
workers_total = Gauge("djs_workers_total", "Registered workers")
queue_messages = Gauge("djs_queue_messages", "RabbitMQ queue depth", ["queue"])
queue_consumers = Gauge("djs_queue_consumers", "RabbitMQ queue consumers", ["queue"])
outbox_unpublished = Gauge("djs_outbox_unpublished", "Outbox events not yet published")
exec_finished_5m = Gauge(
    "djs_executions_finished_5m", "Executions finished in the last 5 minutes", ["result"]
)


async def _refresh_gauges() -> None:
    async with SessionLocal() as db:
        for status, count in (
            await db.execute(
                select(JobExecution.status, func.count(JobExecution.id)).group_by(
                    JobExecution.status
                )
            )
        ).all():
            executions.labels(status=status.value).set(count)
        for status, count in (
            await db.execute(select(Job.status, func.count(Job.id)).group_by(Job.status))
        ).all():
            jobs.labels(status=status.value).set(count)
        online = (
            await db.execute(
                select(func.count(Worker.id)).where(
                    Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY])
                )
            )
        ).scalar_one()
        workers_online.set(online)
        workers_total.set(
            (await db.execute(select(func.count(Worker.id)))).scalar_one()
        )
        outbox_unpublished.set(
            (
                await db.execute(
                    select(func.count(OutboxEvent.id)).where(
                        OutboxEvent.published_at.is_(None)
                    )
                )
            ).scalar_one()
        )
        cutoff = datetime.now(UTC) - timedelta(minutes=5)
        for status, count in (
            await db.execute(
                select(JobExecution.status, func.count(JobExecution.id))
                .where(JobExecution.finished_at >= cutoff)
                .group_by(JobExecution.status)
            )
        ).all():
            result = (
                "success"
                if status == ExecutionStatus.SUCCEEDED
                else "cancelled"
                if status == ExecutionStatus.CANCELLED
                else "failure"
            )
            exec_finished_5m.labels(result=result).set(count)

    pub = BrokerPublisher()
    try:
        for name in (TASKS_QUEUE, DLQ_QUEUE):
            try:
                stats = await pub.queue_stats(name)
                queue_messages.labels(queue=name).set(stats["messages"])
                queue_consumers.labels(queue=name).set(stats["consumers"])
            except Exception:
                queue_messages.labels(queue=name).set(0)
                queue_consumers.labels(queue=name).set(0)
    finally:
        await pub.close()


async def render_metrics() -> tuple[bytes, str]:
    try:
        await _refresh_gauges()
    except Exception as exc:
        # Never fail a scrape because a dependency is down.
        from app.core.logging import get_logger

        get_logger("metrics").warning("metrics_refresh_failed", error=str(exc))
    return generate_latest(), CONTENT_TYPE_LATEST
