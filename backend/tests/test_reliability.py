"""Phase 6 reliability tests: delayed retries, crash recovery, stale-worker
detection, cooperative cancellation, DLQ topology."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.enums import ExecutionStatus, WorkerStatus
from app.models.execution import JobExecution
from app.models.job import Job
from app.models.outbox import OutboxEvent
from app.models.user import User
from app.models.worker import Worker
from app.services import outbox_service, recovery_service
from app.workers.runtime import WorkerRuntime


async def _owner_id() -> int:
    from app.core.security import hash_password

    async with SessionLocal() as db:
        u = (
            await db.execute(select(User).where(User.email == "rel@test.com"))
        ).scalar_one_or_none()
        if u:
            return u.id
        u = User(email="rel@test.com", hashed_password=hash_password("password123"))
        db.add(u)
        await db.commit()
        return u.id


async def _make_job(task_type: str = "noop", **kw) -> int:
    async with SessionLocal() as db:
        job = Job(name="rel-job", task_type=task_type, owner_id=await _owner_id(), **kw)
        db.add(job)
        await db.commit()
        return job.id


async def _make_execution(
    job_id: int,
    status: ExecutionStatus = ExecutionStatus.PENDING,
    attempt: int = 0,
    max_attempts: int = 3,
    **kw,
) -> int:
    async with SessionLocal() as db:
        ex = JobExecution(
            job_id=job_id,
            status=status,
            attempt=attempt,
            max_attempts=max_attempts,
            idempotency_key=f"rel-{job_id}-{attempt}-{status.value}-{kw.get('suffix','x')}",
            priority=5,
            payload={},
            **{k: v for k, v in kw.items() if k != "suffix"},
        )
        db.add(ex)
        await db.commit()
        return ex.id


# ----------------------------------------------------------------------
# Delayed retries via outbox available_at
# ----------------------------------------------------------------------
@pytest.mark.asyncio
async def test_delayed_outbox_event_not_published_until_due():
    future = datetime.now(UTC) + timedelta(hours=1)
    async with SessionLocal() as db:
        db.add(
            OutboxEvent(
                event_type="task.dispatch",
                aggregate_id=1,
                payload={"execution_id": 1, "task_type": "noop", "priority": 5},
                available_at=future,
            )
        )
        await db.commit()

    publisher = AsyncMock()
    async with SessionLocal() as db:
        n = await outbox_service.publish_pending(db, publisher)
    assert n == 0
    publisher.publish_task.assert_not_awaited()

    # Make it due -> publishes
    async with SessionLocal() as db:
        ev = (await db.execute(select(OutboxEvent))).scalar_one()
        ev.available_at = datetime.now(UTC) - timedelta(seconds=1)
        await db.commit()
    async with SessionLocal() as db:
        n = await outbox_service.publish_pending(db, publisher)
    assert n == 1


# ----------------------------------------------------------------------
# Crash recovery: expired leases
# ----------------------------------------------------------------------
@pytest.mark.asyncio
async def test_expired_lease_requeues_when_attempts_remain():
    job_id = await _make_job()
    ex_id = await _make_execution(
        job_id,
        status=ExecutionStatus.RUNNING,
        attempt=1,
        max_attempts=3,
        worker_id="dead-worker",
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=10),
    )
    async with SessionLocal() as db:
        stats = await recovery_service.run_recovery(db)
    assert stats["requeued"] == 1

    async with SessionLocal() as db:
        ex = await db.get(JobExecution, ex_id)
        assert ex.status == ExecutionStatus.RETRYING
        assert ex.lease_expires_at is None
        ev = (
            await db.execute(
                select(OutboxEvent).where(OutboxEvent.aggregate_id == ex_id)
            )
        ).scalar_one()
        assert ev.event_type == "task.dispatch"
        assert ev.published_at is None
        assert ev.payload["task_type"] == "noop"


@pytest.mark.asyncio
async def test_expired_lease_fails_when_attempts_exhausted():
    job_id = await _make_job()
    ex_id = await _make_execution(
        job_id,
        status=ExecutionStatus.RUNNING,
        attempt=3,
        max_attempts=3,
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=10),
    )
    async with SessionLocal() as db:
        stats = await recovery_service.run_recovery(db)
    assert stats["failed"] == 1
    async with SessionLocal() as db:
        ex = await db.get(JobExecution, ex_id)
        assert ex.status == ExecutionStatus.FAILED
        assert ex.finished_at is not None
        assert "lease expired" in ex.error


@pytest.mark.asyncio
async def test_unexpired_lease_untouched():
    job_id = await _make_job()
    ex_id = await _make_execution(
        job_id,
        status=ExecutionStatus.RUNNING,
        attempt=1,
        lease_expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    async with SessionLocal() as db:
        stats = await recovery_service.run_recovery(db)
    assert stats["requeued"] == 0 and stats["failed"] == 0
    async with SessionLocal() as db:
        ex = await db.get(JobExecution, ex_id)
        assert ex.status == ExecutionStatus.RUNNING


# ----------------------------------------------------------------------
# Stale worker detection
# ----------------------------------------------------------------------
@pytest.mark.asyncio
async def test_stale_worker_marked_offline():
    async with SessionLocal() as db:
        w = Worker(
            id="ghost-worker",
            hostname="ghost",
            pid=1,
            status=WorkerStatus.ONLINE,
            last_heartbeat_at=datetime.now(UTC) - timedelta(minutes=10),
        )
        db.add(w)
        await db.commit()

    async with SessionLocal() as db:
        n = await recovery_service.mark_stale_workers(db)
    assert n == 1
    async with SessionLocal() as db:
        w = await db.get(Worker, "ghost-worker")
        assert w.status == WorkerStatus.OFFLINE


# ----------------------------------------------------------------------
# Cooperative cancellation
# ----------------------------------------------------------------------
@pytest.mark.asyncio
async def test_cancel_before_start_skips_execution():
    job_id = await _make_job()
    ex_id = await _make_execution(
        job_id,
        status=ExecutionStatus.PENDING,
        cancel_requested=True,
    )
    rt = WorkerRuntime()
    outcome = await rt.process_payload(
        {
            "execution_id": ex_id,
            "job_id": job_id,
            "task_type": "noop",
            "payload": {},
            "timeout_seconds": 30,
        }
    )
    assert outcome == "cancelled"
    async with SessionLocal() as db:
        ex = await db.get(JobExecution, ex_id)
        assert ex.status == ExecutionStatus.CANCELLED
        assert ex.finished_at is not None


@pytest.mark.asyncio
async def test_cancel_during_sleep_task():
    """A running sleep handler is aborted when cancel_requested flips."""
    job_id = await _make_job()
    ex_id = await _make_execution(
        job_id, status=ExecutionStatus.PENDING, max_attempts=1
    )
    rt = WorkerRuntime()

    async def flip_flag():
        await asyncio.sleep(1.5)
        async with SessionLocal() as db:
            ex = await db.get(JobExecution, ex_id)
            ex.cancel_requested = True
            await db.commit()

    flipper = asyncio.create_task(flip_flag())
    outcome = await rt.process_payload(
        {
            "execution_id": ex_id,
            "job_id": job_id,
            "task_type": "sleep",
            "payload": {"seconds": 30},
            "timeout_seconds": 60,
        }
    )
    await flipper
    assert outcome == "cancelled"
    async with SessionLocal() as db:
        ex = await db.get(JobExecution, ex_id)
        assert ex.status == ExecutionStatus.CANCELLED


# ----------------------------------------------------------------------
# DLQ topology (requires local RabbitMQ — skips if unreachable)
# ----------------------------------------------------------------------
@pytest.mark.asyncio
async def test_dlq_topology_declared():
    import aio_pika

    try:
        conn = await aio_pika.connect_robust("amqp://djs:djs@localhost:5672/")
    except Exception as exc:
        pytest.skip(f"RabbitMQ unavailable: {exc}")
    try:
        async with conn:
            ch = await conn.channel()
            from app.broker.topology import DLQ_QUEUE, declare_topology

            await declare_topology(ch)
            dlq = await ch.declare_queue(DLQ_QUEUE, passive=True)
            assert dlq.declaration_result is not None
    finally:
        await conn.close()
