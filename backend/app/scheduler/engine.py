"""Distributed scheduler engine.

Each tick claims due schedules with SELECT ... FOR UPDATE SKIP LOCKED so
multiple scheduler replicas never dispatch the same schedule. For every
claimed schedule we create the execution + outbox event + schedule advance
in ONE transaction — dispatch is atomic with schedule bookkeeping.

Missed-run policy (bounded catch-up): if a schedule is overdue by many
slots (scheduler downtime), we dispatch exactly ONE execution for the
current slot and advance next_run_at to the next future occurrence —
never a thundering-herd replay of every missed slot.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.dependency import JobDependency
from app.models.enums import ExecutionStatus, JobStatus, ScheduleKind
from app.models.execution import JobExecution
from app.models.job import Job
from app.models.outbox import OutboxEvent
from app.models.schedule import JobSchedule
from app.services.schedule_service import compute_next_run_at

logger = get_logger("scheduler.engine")
settings = get_settings()

TERMINAL = {
    ExecutionStatus.SUCCEEDED,
    ExecutionStatus.FAILED,
    ExecutionStatus.CANCELLED,
    ExecutionStatus.DEAD_LETTERED,
}


async def _deps_satisfied(db: AsyncSession, job_id: int) -> bool:
    """All declared dependencies must have a latest execution that SUCCEEDED."""
    deps = (
        await db.execute(
            select(JobDependency.depends_on_job_id).where(JobDependency.job_id == job_id)
        )
    ).scalars().all()
    for dep_job_id in deps:
        latest = (
            await db.execute(
                select(JobExecution.status)
                .where(JobExecution.job_id == dep_job_id)
                .order_by(JobExecution.id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest != ExecutionStatus.SUCCEEDED:
            return False
    return True


def _advance_schedule(schedule: JobSchedule, now: datetime) -> None:
    """Move next_run_at forward; disable one-time schedules after firing."""
    if schedule.kind == ScheduleKind.ONCE:
        schedule.enabled = False
        schedule.next_run_at = None
        return
    nxt = compute_next_run_at(
        "cron", None, schedule.cron_expr, schedule.timezone
    )
    # Guard against croniter returning a time still in the past (clock skew)
    schedule.next_run_at = nxt if nxt and nxt > now else now


async def scan_due(db: AsyncSession, batch_size: int | None = None) -> dict[str, int]:
    """Claim and dispatch due schedules. Returns stats for observability."""
    batch = batch_size or settings.scheduler_batch_size
    now = datetime.now(UTC)

    stmt = (
        select(JobSchedule)
        .join(Job, JobSchedule.job_id == Job.id)
        .where(
            JobSchedule.enabled.is_(True),
            JobSchedule.next_run_at.is_not(None),
            JobSchedule.next_run_at <= now,
            Job.status == JobStatus.ACTIVE,
        )
        .order_by(JobSchedule.next_run_at)
        .limit(batch)
        .with_for_update(skip_locked=True, of=JobSchedule)
        .options(selectinload(JobSchedule.job))
    )
    schedules = list((await db.execute(stmt)).scalars().unique().all())

    dispatched = skipped_deps = 0
    for sched in schedules:
        slot = sched.next_run_at
        if slot is None:  # guaranteed by the WHERE clause; defensive
            continue
        job = sched.job

        if not await _deps_satisfied(db, job.id):
            skipped_deps += 1
            logger.info("schedule_skipped_unmet_deps", schedule_id=sched.id, job_id=job.id)
            if sched.kind == ScheduleKind.ONCE:
                # One-time schedules must not be consumed while deps are
                # unmet — keep them pending and re-check on the next poll.
                sched.next_run_at = now + timedelta(
                    seconds=settings.scheduler_poll_interval
                )
            else:
                _advance_schedule(sched, now)
            continue

        payload = sched.payload_override if sched.payload_override is not None else job.payload
        idem_key = f"sched-{sched.id}-{int(slot.timestamp())}"

        # Idempotent re-dispatch guard: if an execution for this slot already
        # exists (e.g. retried transaction edge), don't create a second one.
        existing = (
            await db.execute(
                select(JobExecution.id).where(JobExecution.idempotency_key == idem_key)
            )
        ).scalar_one_or_none()
        if existing is not None:
            _advance_schedule(sched, now)
            continue

        execution = JobExecution(
            job_id=job.id,
            schedule_id=sched.id,
            status=ExecutionStatus.PENDING,
            attempt=0,
            max_attempts=job.max_retries + 1,
            idempotency_key=idem_key,
            priority=job.priority,
            payload=payload,
            scheduled_for=slot,
        )
        db.add(execution)
        await db.flush()

        db.add(
            OutboxEvent(
                event_type="task.dispatch",
                aggregate_id=execution.id,
                payload={
                    "execution_id": execution.id,
                    "job_id": job.id,
                    "task_type": job.task_type,
                    "payload": payload,
                    "priority": job.priority,
                    "timeout_seconds": job.timeout_seconds,
                    "attempt": 0,
                },
            )
        )

        sched.last_run_at = slot
        _advance_schedule(sched, now)
        dispatched += 1

    await db.commit()
    if dispatched or skipped_deps:
        logger.info(
            "scan_complete",
            claimed=len(schedules),
            dispatched=dispatched,
            skipped_deps=skipped_deps,
        )
    return {"claimed": len(schedules), "dispatched": dispatched, "skipped_deps": skipped_deps}
