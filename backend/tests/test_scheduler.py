"""Scheduler engine + outbox publisher tests (real Postgres, fake broker)."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.enums import ExecutionStatus, JobStatus, ScheduleKind
from app.models.execution import JobExecution
from app.models.job import Job
from app.models.outbox import OutboxEvent
from app.models.schedule import JobSchedule
from app.scheduler.engine import scan_due
from app.services import outbox_service


async def _owner_id() -> int:
    from app.core.security import hash_password
    from app.models.user import User

    async with SessionLocal() as db:
        existing = (
            await db.execute(select(User).where(User.email == "owner@test.com"))
        ).scalar_one_or_none()
        if existing:
            return existing.id
        u = User(email="owner@test.com", hashed_password=hash_password("password123"))
        db.add(u)
        await db.commit()
        return u.id


async def _make_job_with_schedule(
    *,
    next_run_at: datetime,
    kind: ScheduleKind = ScheduleKind.CRON,
    cron_expr: str = "* * * * *",
    job_status: JobStatus = JobStatus.ACTIVE,
    payload: dict | None = None,
) -> tuple[int, int]:
    owner_id = await _owner_id()
    async with SessionLocal() as db:
        job = Job(
            name="sched-job",
            task_type="noop",
            payload=payload or {"x": 1},
            status=job_status,
            owner_id=owner_id,
        )
        db.add(job)
        await db.flush()
        sched = JobSchedule(
            job_id=job.id,
            kind=kind,
            cron_expr=cron_expr if kind == ScheduleKind.CRON else None,
            timezone="UTC",
            enabled=True,
            next_run_at=next_run_at,
        )
        db.add(sched)
        await db.commit()
        return job.id, sched.id


@pytest.mark.asyncio
async def test_due_cron_schedule_dispatches_execution_and_outbox():
    job_id, sched_id = await _make_job_with_schedule(
        next_run_at=datetime.now(UTC) - timedelta(seconds=1)
    )
    async with SessionLocal() as db:
        stats = await scan_due(db)
    assert stats["dispatched"] == 1

    async with SessionLocal() as db:
        ex = (
            await db.execute(select(JobExecution).where(JobExecution.job_id == job_id))
        ).scalar_one()
        assert ex.status == ExecutionStatus.PENDING
        assert ex.schedule_id == sched_id
        assert ex.idempotency_key == f"sched-{sched_id}-{int(ex.scheduled_for.timestamp())}"

        outbox = (
            await db.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == ex.id))
        ).scalar_one()
        assert outbox.event_type == "task.dispatch"
        assert outbox.payload["task_type"] == "noop"
        assert outbox.published_at is None

        sched = await db.get(JobSchedule, sched_id)
        assert sched.last_run_at is not None
        assert sched.next_run_at is not None and sched.next_run_at > datetime.now(UTC)


@pytest.mark.asyncio
async def test_future_schedule_not_dispatched():
    await _make_job_with_schedule(next_run_at=datetime.now(UTC) + timedelta(hours=1))
    async with SessionLocal() as db:
        stats = await scan_due(db)
    assert stats["claimed"] == 0


@pytest.mark.asyncio
async def test_paused_job_schedule_not_dispatched():
    await _make_job_with_schedule(
        next_run_at=datetime.now(UTC) - timedelta(seconds=1),
        job_status=JobStatus.PAUSED,
    )
    async with SessionLocal() as db:
        stats = await scan_due(db)
    assert stats["claimed"] == 0


@pytest.mark.asyncio
async def test_once_schedule_disables_after_firing():
    run_at = datetime.now(UTC) - timedelta(seconds=5)
    async with SessionLocal() as db:
        job = Job(name="once", task_type="noop", owner_id=await _owner_id())
        db.add(job)
        await db.flush()
        sched = JobSchedule(
            job_id=job.id, kind=ScheduleKind.ONCE, run_at=run_at,
            timezone="UTC", enabled=True, next_run_at=run_at,
        )
        db.add(sched)
        await db.commit()
        sched_id = sched.id

    async with SessionLocal() as db:
        await scan_due(db)
    async with SessionLocal() as db:
        sched = await db.get(JobSchedule, sched_id)
        assert sched.enabled is False
        assert sched.next_run_at is None

        # Second scan must not dispatch again
        stats = await scan_due(db)
        assert stats["claimed"] == 0
        count = (
            await db.execute(
                select(JobExecution).where(JobExecution.schedule_id == sched_id)
            )
        ).scalars().all()
        assert len(count) == 1


@pytest.mark.asyncio
async def test_scan_is_idempotent_for_same_slot():
    """Re-running scan after dispatch must not duplicate executions —
    idempotency key guard + schedule advance prevent it."""
    await _make_job_with_schedule(next_run_at=datetime.now(UTC) - timedelta(seconds=1))
    async with SessionLocal() as db:
        await scan_due(db)
    async with SessionLocal() as db:
        stats = await scan_due(db)
    assert stats["dispatched"] == 0
    async with SessionLocal() as db:
        total = (await db.execute(select(JobExecution))).scalars().all()
        assert len(total) == 1


@pytest.mark.asyncio
async def test_unmet_dependency_skips_but_advances_schedule():
    async with SessionLocal() as db:
        dep = Job(name="dep", task_type="noop", owner_id=await _owner_id())
        db.add(dep)
        await db.flush()
        from app.models.dependency import JobDependency

        job = Job(name="child", task_type="noop", owner_id=await _owner_id())
        db.add(job)
        await db.flush()
        db.add(JobDependency(job_id=job.id, depends_on_job_id=dep.id))
        sched = JobSchedule(
            job_id=job.id, kind=ScheduleKind.CRON, cron_expr="* * * * *",
            timezone="UTC", enabled=True,
            next_run_at=datetime.now(UTC) - timedelta(seconds=1),
        )
        db.add(sched)
        await db.commit()
        sched_id = sched.id

    async with SessionLocal() as db:
        stats = await scan_due(db)
    assert stats["skipped_deps"] == 1
    async with SessionLocal() as db:
        sched = await db.get(JobSchedule, sched_id)
        assert sched.next_run_at is not None and sched.next_run_at > datetime.now(UTC)
        execs = (
            await db.execute(select(JobExecution).where(JobExecution.schedule_id == sched_id))
        ).scalars().all()
        assert execs == []


@pytest.mark.asyncio
async def test_unmet_dependency_keeps_once_schedule_pending():
    """A one-time schedule blocked by unmet deps must NOT be consumed —
    it should stay due (throttled) until the dependency succeeds."""
    from app.models.dependency import JobDependency

    owner_id = await _owner_id()
    async with SessionLocal() as db:
        dep = Job(name="dep-once", task_type="noop", owner_id=owner_id)
        db.add(dep)
        await db.flush()
        job = Job(name="child-once", task_type="noop", owner_id=owner_id)
        db.add(job)
        await db.flush()
        db.add(JobDependency(job_id=job.id, depends_on_job_id=dep.id))
        sched = JobSchedule(
            job_id=job.id, kind=ScheduleKind.ONCE, timezone="UTC", enabled=True,
            next_run_at=datetime.now(UTC) - timedelta(seconds=1),
        )
        db.add(sched)
        await db.commit()
        sched_id = sched.id

    async with SessionLocal() as db:
        stats = await scan_due(db)
    assert stats["skipped_deps"] == 1

    async with SessionLocal() as db:
        sched = await db.get(JobSchedule, sched_id)
        # still enabled and scheduled in the near future (throttled retry)
        assert sched.enabled is True
        assert sched.next_run_at is not None
        assert sched.next_run_at > datetime.now(UTC)
        execs = (
            await db.execute(select(JobExecution).where(JobExecution.schedule_id == sched_id))
        ).scalars().all()
        assert execs == []


@pytest.mark.asyncio
async def test_outbox_publisher_marks_published_on_confirm():
    async with SessionLocal() as db:
        job = Job(name="j", task_type="noop", owner_id=await _owner_id())
        db.add(job)
        await db.flush()
        db.add(
            OutboxEvent(
                event_type="task.dispatch",
                aggregate_id=1,
                payload={"execution_id": 1, "task_type": "noop", "priority": 5},
            )
        )
        await db.commit()

    publisher = AsyncMock()
    async with SessionLocal() as db:
        n = await outbox_service.publish_pending(db, publisher)
    assert n == 1
    publisher.publish_task.assert_awaited_once()

    async with SessionLocal() as db:
        ev = (await db.execute(select(OutboxEvent))).scalar_one()
        assert ev.published_at is not None
        # Second drain publishes nothing
        n2 = await outbox_service.publish_pending(db, publisher)
        assert n2 == 0


@pytest.mark.asyncio
async def test_outbox_broker_failure_keeps_event_unpublished():
    async with SessionLocal() as db:
        db.add(
            OutboxEvent(
                event_type="task.dispatch", aggregate_id=2,
                payload={"execution_id": 2, "task_type": "noop", "priority": 5},
            )
        )
        await db.commit()

    publisher = AsyncMock()
    publisher.publish_task.side_effect = ConnectionError("broker down")
    async with SessionLocal() as db:
        n = await outbox_service.publish_pending(db, publisher)
    assert n == 0

    async with SessionLocal() as db:
        ev = (await db.execute(select(OutboxEvent))).scalar_one()
        assert ev.published_at is None
        assert ev.attempts == 1
        assert "broker down" in ev.last_error
