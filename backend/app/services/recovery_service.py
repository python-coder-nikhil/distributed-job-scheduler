"""Crash recovery + stale-worker detection.

Runs inside the scheduler loop each tick:

1. RUNNING executions whose lease expired (worker died mid-task) are
   requeued: attempt < max -> RETRYING + outbox republish; exhausted ->
   FAILED. SKIP LOCKED keeps it safe with multiple scheduler replicas.
2. Workers whose last heartbeat is older than the stale threshold are
   marked OFFLINE so the dashboard reflects reality.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.enums import ExecutionStatus, WorkerStatus
from app.models.execution import JobExecution
from app.models.job import Job
from app.models.outbox import OutboxEvent
from app.models.worker import Worker

logger = get_logger("recovery")
settings = get_settings()

# Heartbeats every worker_heartbeat_interval s; 3x = definitely dead.
STALE_AFTER = timedelta(seconds=settings.worker_heartbeat_interval * 3)


def _dispatch_payload(ex: JobExecution, job: Job) -> dict:
    return {
        "execution_id": ex.id,
        "job_id": ex.job_id,
        "task_type": job.task_type,
        "payload": ex.payload,
        "priority": ex.priority,
        "timeout_seconds": job.timeout_seconds,
        "attempt": ex.attempt,
    }


async def recover_expired_leases(db: AsyncSession) -> dict[str, int]:
    """Requeue or fail RUNNING executions with expired leases."""
    now = datetime.now(UTC)
    rows = (
        await db.execute(
            select(JobExecution, Job)
            .join(Job, JobExecution.job_id == Job.id)
            .where(
                JobExecution.status == ExecutionStatus.RUNNING,
                JobExecution.lease_expires_at.is_not(None),
                JobExecution.lease_expires_at < now,
            )
            .with_for_update(skip_locked=True, of=JobExecution)
        )
    ).all()

    requeued = failed = 0
    for ex, job in rows:
        if ex.attempt < ex.max_attempts:
            ex.status = ExecutionStatus.RETRYING
            ex.lease_expires_at = None
            db.add(
                OutboxEvent(
                    event_type="task.dispatch",
                    aggregate_id=ex.id,
                    payload=_dispatch_payload(ex, job),
                    available_at=now,  # immediate — lease already expired
                )
            )
            requeued += 1
            logger.warning(
                "lease_expired_requeued",
                execution_id=ex.id,
                attempt=ex.attempt,
            )
        else:
            ex.status = ExecutionStatus.FAILED
            ex.finished_at = now
            ex.lease_expires_at = None
            ex.error = (ex.error or "") + " | lease expired, attempts exhausted"[:3900]
            failed += 1
            from app.models.enums import NotificationType
            from app.services.notification_service import notify

            await notify(
                db,
                NotificationType.FAILURE,
                f"Execution {ex.id} failed after worker crash",
                f"Job {ex.job_id}: lease expired with attempts exhausted.",
                link=f"/jobs/{ex.job_id}",
            )
            logger.error("lease_expired_failed", execution_id=ex.id)

    if rows:
        await db.commit()
    return {"requeued": requeued, "failed": failed}


async def mark_stale_workers(db: AsyncSession) -> int:
    """Mark workers OFFLINE when their heartbeat is older than the
    stale threshold (worker process died without clean shutdown)."""
    cutoff = datetime.now(UTC) - STALE_AFTER
    res = await db.execute(
        select(Worker).where(
            Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY]),
            (Worker.last_heartbeat_at.is_(None))
            | (Worker.last_heartbeat_at < cutoff),
        )
    )
    stale = list(res.scalars().all())
    for w in stale:
        w.status = WorkerStatus.OFFLINE
    if stale:
        from app.models.enums import NotificationType
        from app.services.notification_service import notify

        for w in stale:
            await notify(
                db,
                NotificationType.WORKER_OFFLINE,
                f"Worker '{w.id}' went offline",
                "Heartbeat lost — the worker may have crashed.",
                link="/workers",
            )
        await db.commit()
        logger.info("workers_marked_offline", count=len(stale))
    return len(stale)


async def prune_outbox(db: AsyncSession, older_than_days: int = 7) -> int:
    """Delete published outbox events older than N days — the table is an
    audit/dispatch log, not permanent storage."""
    from sqlalchemy import delete

    cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
    res = await db.execute(
        delete(OutboxEvent).where(
            OutboxEvent.published_at.is_not(None),
            OutboxEvent.published_at < cutoff,
        )
    )
    if res.rowcount:
        await db.commit()
        logger.info("outbox_pruned", count=res.rowcount)
    return res.rowcount or 0


async def prune_heartbeats(db: AsyncSession, older_than_days: int = 7) -> int:
    """Heartbeats are written every worker_heartbeat_interval seconds per
    worker — without pruning the table grows ~8.6k rows/day/worker."""
    from sqlalchemy import delete

    from app.models.heartbeat import WorkerHeartbeat

    cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
    res = await db.execute(
        delete(WorkerHeartbeat).where(WorkerHeartbeat.timestamp < cutoff)
    )
    if res.rowcount:
        await db.commit()
        logger.info("heartbeats_pruned", count=res.rowcount)
    return res.rowcount or 0


async def prune_logs(db: AsyncSession, older_than_days: int = 30) -> int:
    """Job logs are append-only audit data; keep 30 days by default."""
    from sqlalchemy import delete

    from app.models.log import JobLog

    cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
    res = await db.execute(delete(JobLog).where(JobLog.timestamp < cutoff))
    if res.rowcount:
        await db.commit()
        logger.info("logs_pruned", count=res.rowcount)
    return res.rowcount or 0


async def run_recovery(db: AsyncSession) -> dict[str, int]:
    leases = await recover_expired_leases(db)
    stale = await mark_stale_workers(db)
    pruned = await prune_outbox(db)
    heartbeats_pruned = await prune_heartbeats(db)
    logs_pruned = await prune_logs(db)
    if leases["requeued"] or leases["failed"] or stale or pruned:
        logger.info("recovery_run", **leases, stale_workers=stale, outbox_pruned=pruned)
    return {
        **leases,
        "stale_workers": stale,
        "outbox_pruned": pruned,
        "heartbeats_pruned": heartbeats_pruned,
        "logs_pruned": logs_pruned,
    }
