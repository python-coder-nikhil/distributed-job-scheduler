"""Worker runtime + task registry tests (real Postgres, no broker needed —
process_payload is exercised directly)."""

import pytest
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.enums import ExecutionStatus
from app.models.execution import JobExecution
from app.models.job import Job
from app.models.log import JobLog
from app.models.outbox import OutboxEvent
from app.models.user import User
from app.tasks.registry import get_task_handler, registered_task_names
from app.workers.runtime import WorkerRuntime


async def _owner_id() -> int:
    from app.core.security import hash_password

    async with SessionLocal() as db:
        u = (
            await db.execute(select(User).where(User.email == "wowner@test.com"))
        ).scalar_one_or_none()
        if u:
            return u.id
        u = User(email="wowner@test.com", hashed_password=hash_password("password123"))
        db.add(u)
        await db.commit()
        return u.id


async def _make_execution(
    task_type: str = "noop",
    payload: dict | None = None,
    max_retries: int = 0,
) -> tuple[int, int]:
    """Returns (job_id, execution_id) with a PENDING execution."""
    async with SessionLocal() as db:
        job = Job(
            name="wjob",
            task_type=task_type,
            payload=payload or {},
            max_retries=max_retries,
            owner_id=await _owner_id(),
        )
        db.add(job)
        await db.flush()
        ex = JobExecution(
            job_id=job.id,
            status=ExecutionStatus.PENDING,
            attempt=0,
            max_attempts=max_retries + 1,
            idempotency_key=f"test-{job.id}",
            priority=5,
            payload=payload or {},
        )
        db.add(ex)
        await db.commit()
        return job.id, ex.id


def _dispatch(execution_id: int, job_id: int, task_type: str, payload=None, timeout=60):
    return {
        "execution_id": execution_id,
        "job_id": job_id,
        "task_type": task_type,
        "payload": payload or {},
        "priority": 5,
        "timeout_seconds": timeout,
        "attempt": 0,
    }


async def _get_execution(execution_id: int) -> JobExecution:
    async with SessionLocal() as db:
        return await db.get(JobExecution, execution_id)


@pytest.mark.asyncio
async def test_registry_has_builtins():
    names = registered_task_names()
    for expected in ("noop", "echo", "sleep", "fail"):
        assert expected in names
    assert get_task_handler("noop") is not None
    with pytest.raises(ValueError, match="Unknown task type"):
        get_task_handler("definitely_not_a_task")


@pytest.mark.asyncio
async def test_successful_execution():
    job_id, ex_id = await _make_execution("echo", {"hello": "world"})
    rt = WorkerRuntime()
    await rt._register_worker()

    outcome = await rt.process_payload(_dispatch(ex_id, job_id, "echo", {"hello": "world"}))
    assert outcome == "succeeded"

    ex = await _get_execution(ex_id)
    assert ex.status == ExecutionStatus.SUCCEEDED
    assert ex.attempt == 1
    assert ex.worker_id == rt.worker_id
    assert ex.started_at is not None and ex.finished_at is not None
    assert ex.result == {"echo": {"hello": "world"}}
    assert ex.lease_expires_at is None

    async with SessionLocal() as db:
        logs = (
            await db.execute(select(JobLog).where(JobLog.execution_id == ex_id))
        ).scalars().all()
        messages = [log.message for log in logs]
        assert any("attempt 1 started" in m for m in messages)
        assert any("succeeded" in m for m in messages)

        from app.models.worker import Worker

        worker = await db.get(Worker, rt.worker_id)
        assert worker is not None
        assert worker.total_processed == 1
        assert worker.total_failed == 0


@pytest.mark.asyncio
async def test_failed_task_retries_then_fails():
    job_id, ex_id = await _make_execution("fail", {"message": "boom"}, max_retries=1)
    rt = WorkerRuntime()

    # attempt 1 -> RETRYING + republish outbox event
    outcome = await rt.process_payload(_dispatch(ex_id, job_id, "fail", {"message": "boom"}))
    assert outcome == "retrying"
    ex = await _get_execution(ex_id)
    assert ex.status == ExecutionStatus.RETRYING
    assert ex.attempt == 1
    assert "boom" in ex.error

    async with SessionLocal() as db:
        ev = (
            await db.execute(
                select(OutboxEvent).where(OutboxEvent.aggregate_id == ex_id)
            )
        ).scalar_one()
        assert ev.event_type == "task.dispatch"
        assert ev.published_at is None

    # attempt 2 (redelivery of retry) -> FAILED (attempt == max_attempts)
    outcome = await rt.process_payload(_dispatch(ex_id, job_id, "fail", {"message": "boom"}))
    assert outcome == "failed"
    ex = await _get_execution(ex_id)
    assert ex.status == ExecutionStatus.FAILED
    assert ex.attempt == 2
    assert ex.finished_at is not None


@pytest.mark.asyncio
async def test_no_retries_left_fails_immediately():
    job_id, ex_id = await _make_execution("fail", max_retries=0)
    rt = WorkerRuntime()
    outcome = await rt.process_payload(_dispatch(ex_id, job_id, "fail"))
    assert outcome == "failed"
    ex = await _get_execution(ex_id)
    assert ex.status == ExecutionStatus.FAILED
    assert ex.attempt == 1


@pytest.mark.asyncio
async def test_unknown_task_type_fails_safely():
    job_id, ex_id = await _make_execution("rm_rf_root")
    rt = WorkerRuntime()
    outcome = await rt.process_payload(_dispatch(ex_id, job_id, "rm_rf_root"))
    assert outcome == "failed"
    ex = await _get_execution(ex_id)
    assert ex.status == ExecutionStatus.FAILED
    assert "Unknown task type" in ex.error


@pytest.mark.asyncio
async def test_duplicate_delivery_is_skipped():
    job_id, ex_id = await _make_execution("noop")
    rt = WorkerRuntime()
    assert await rt.process_payload(_dispatch(ex_id, job_id, "noop")) == "succeeded"
    # Redelivery of the same message must not re-execute
    assert await rt.process_payload(_dispatch(ex_id, job_id, "noop")) == "skipped"
    ex = await _get_execution(ex_id)
    assert ex.status == ExecutionStatus.SUCCEEDED
    assert ex.attempt == 1  # not incremented twice


@pytest.mark.asyncio
async def test_nonexistent_execution_skipped():
    rt = WorkerRuntime()
    outcome = await rt.process_payload(_dispatch(999999, 1, "noop"))
    assert outcome == "skipped"
