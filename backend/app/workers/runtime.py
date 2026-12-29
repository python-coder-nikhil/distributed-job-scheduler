"""Worker runtime: consumes task.dispatch messages from RabbitMQ, claims
the matching execution row, runs the registered handler, and reports the
outcome — all with manual acks after DB commit.

Reliability contract:
- Ack only after the outcome is committed to Postgres (or the message is
  proven undeliverable/duplicate).
- Claim is an atomic conditional UPDATE — redelivered or duplicated
  messages are skipped, never double-executed.
- A crash mid-execution leaves status=RUNNING with a lease; the Phase 6
  recovery loop requeues it. Handlers must be idempotent regardless.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import uuid
from datetime import UTC, datetime, timedelta

import aio_pika
from aio_pika.abc import (
    AbstractChannel,
    AbstractIncomingMessage,
    AbstractQueue,
    AbstractRobustConnection,
)
from sqlalchemy import func, select, update

from app.broker.publisher import TASKS_QUEUE
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.models.enums import ExecutionStatus, LogLevel, WorkerStatus
from app.models.execution import JobExecution
from app.models.heartbeat import WorkerHeartbeat
from app.models.job import Job
from app.models.log import JobLog
from app.models.outbox import OutboxEvent
from app.models.worker import Worker
from app.tasks import builtins  # noqa: F401 - registers handlers
from app.tasks.registry import get_task_handler, registered_task_names

logger = get_logger("worker.runtime")
settings = get_settings()

CLAIMABLE = (
    ExecutionStatus.PENDING,
    ExecutionStatus.QUEUED,
    ExecutionStatus.RETRYING,
)


class WorkerRuntime:
    def __init__(self) -> None:
        self.worker_id = (
            f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        )
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractChannel | None = None
        self._queue: AbstractQueue | None = None
        self._consume_tag = None
        self._heartbeat_task: asyncio.Task | None = None
        self._semaphore = asyncio.Semaphore(settings.worker_concurrency)
        self._active = 0
        self._stopping = asyncio.Event()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    async def start(self) -> None:
        await self._register_worker()
        await self._connect_broker()
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        logger.info(
            "worker_consuming",
            worker_id=self.worker_id,
            queue=TASKS_QUEUE,
            concurrency=settings.worker_concurrency,
            handlers=registered_task_names(),
        )
        await self._stopping.wait()

    async def stop(self) -> None:
        self._stopping.set()
        if self._consume_tag and self._queue:
            await self._queue.cancel(self._consume_tag)
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
        await self._set_worker_status(WorkerStatus.OFFLINE)
        try:
            if self._channel:
                await self._channel.close()
            if self._connection:
                await self._connection.close()
        except Exception:
            logger.exception("worker_broker_close_failed")
        logger.info("worker_stopped", worker_id=self.worker_id)

    async def _connect_broker(self) -> None:
        self._connection = await aio_pika.connect_robust(settings.rabbitmq_url)
        self._channel = await self._connection.channel()
        from app.broker.topology import declare_topology

        await declare_topology(self._channel)
        self._queue = await self._channel.declare_queue(TASKS_QUEUE, passive=True)
        await self._queue.consume(self._on_message)

    # ------------------------------------------------------------------
    # Worker registration + heartbeats
    # ------------------------------------------------------------------
    async def _register_worker(self) -> None:
        async with SessionLocal() as db:
            worker = await db.get(Worker, self.worker_id)
            if worker is None:
                worker = Worker(id=self.worker_id)
                db.add(worker)
            worker.hostname = socket.gethostname()
            worker.pid = os.getpid()
            worker.status = WorkerStatus.ONLINE
            worker.concurrency = settings.worker_concurrency
            worker.max_concurrency = settings.worker_concurrency
            worker.task_handlers = registered_task_names()
            worker.last_heartbeat_at = datetime.now(UTC)
            await db.commit()

    async def _set_worker_status(self, status: WorkerStatus) -> None:
        try:
            async with SessionLocal() as db:
                worker = await db.get(Worker, self.worker_id)
                if worker:
                    worker.status = status
                    await db.commit()
        except Exception:
            logger.exception("worker_status_update_failed")

    async def _heartbeat_loop(self) -> None:
        while True:
            try:
                async with SessionLocal() as db:
                    worker = await db.get(Worker, self.worker_id)
                    if worker is None:
                        return
                    worker.last_heartbeat_at = datetime.now(UTC)
                    worker.active_tasks = self._active
                    worker.status = (
                        WorkerStatus.BUSY
                        if self._active >= worker.max_concurrency
                        else WorkerStatus.ONLINE
                    )
                    db.add(
                        WorkerHeartbeat(
                            worker_id=self.worker_id, active_tasks=self._active
                        )
                    )
                    await db.commit()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("heartbeat_failed")
            await asyncio.sleep(settings.worker_heartbeat_interval)

    # ------------------------------------------------------------------
    # Message handling
    # ------------------------------------------------------------------
    async def _on_message(self, message: AbstractIncomingMessage) -> None:
        """aio-pika consumer callback. Spawns bounded concurrent processing;
        the message is acked inside process_payload's caller after the DB
        outcome is committed."""
        async with self._semaphore:
            self._active += 1
            try:
                await self.process_message(message)
            finally:
                self._active -= 1

    async def process_message(self, message: AbstractIncomingMessage) -> None:
        try:
            payload = json.loads(message.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            logger.warning("dropping_malformed_message", body=bytes(message.body)[:200])
            # Poison message — dead-letter it for inspection instead of acking.
            await message.nack(requeue=False)
            return
        try:
            outcome = await self.process_payload(payload)
        except Exception:
            # Infra failure (DB/broker) before an outcome was recorded —
            # requeue so the message is redelivered rather than lost.
            logger.exception("process_payload_failed", payload=payload)
            await message.nack(requeue=True)
            return
        if outcome == "failed":
            # Terminal failure already recorded in DB — dead-letter the
            # message so ops can inspect/replay it from tasks.dlq.
            await message.nack(requeue=False)
        else:
            await message.ack()

    async def process_payload(self, payload: dict) -> str:
        """Claim → execute → report for one dispatch payload.

        Returns 'succeeded' | 'failed' | 'retrying' | 'cancelled' | 'skipped'."""
        execution_id = int(payload["execution_id"])

        # ---- Claim (atomic; duplicates/redeliveries lose the race) ----
        async with SessionLocal() as db:
            now = datetime.now(UTC)
            res = await db.execute(
                update(JobExecution)
                .where(
                    JobExecution.id == execution_id,
                    JobExecution.status.in_(CLAIMABLE),
                )
                .values(
                    status=ExecutionStatus.RUNNING,
                    worker_id=self.worker_id,
                    attempt=JobExecution.attempt + 1,
                    started_at=now,
                    queued_at=func.coalesce(JobExecution.queued_at, now),
                    lease_expires_at=now
                    + timedelta(seconds=settings.execution_lease_seconds),
                    error=None,
                )
            )
            if res.rowcount == 0:
                await db.commit()
                logger.info("execution_skip_not_claimable", execution_id=execution_id)
                return "skipped"
            execution = await db.get(JobExecution, execution_id)
            await db.commit()
        if execution is None:  # row deleted between claim and fetch
            return "skipped"

        # Cooperative cancel claimed before we started — don't run at all.
        if execution.cancel_requested:
            await self._report_cancelled(execution, "cancelled before start")
            return "cancelled"

        await self._log(execution_id, LogLevel.INFO, f"attempt {execution.attempt} started")

        # ---- Execute (with cancel watcher + timeout) ----
        started = datetime.now(UTC)
        try:
            result = await self._run_handler(execution, payload)
        except asyncio.CancelledError:
            # Watcher cancelled the handler task after cancel_requested.
            await self._report_cancelled(execution, "cancelled during execution")
            return "cancelled"
        except Exception as exc:
            return await self._report_failure(execution, exc)

        duration_ms = int((datetime.now(UTC) - started).total_seconds() * 1000)
        await self._report_success(execution, result, duration_ms)
        return "succeeded"

    async def _run_handler(self, execution: JobExecution, payload: dict):
        """Run the task handler under a timeout while polling the
        cancel_requested flag (~1s granularity) and renewing the execution
        lease so long-running tasks aren't reclaimed by crash recovery."""
        handler = get_task_handler(payload["task_type"])
        task = asyncio.ensure_future(
            asyncio.wait_for(
                handler(payload.get("payload") or {}, execution),
                timeout=float(payload.get("timeout_seconds") or 300),
            )
        )
        lease_seconds = settings.execution_lease_seconds
        renew_every = max(5.0, lease_seconds / 3)
        last_renew = datetime.now(UTC)
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=1.0)
                if done:
                    return task.result()
                now = datetime.now(UTC)
                if (now - last_renew).total_seconds() >= renew_every:
                    await self._renew_lease(execution.id, now + timedelta(seconds=lease_seconds))
                    last_renew = now
                if await self._cancel_requested(execution.id):
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
                    except Exception as exc:
                        logger.debug("cancelled_handler_raised", error=str(exc))
                    raise asyncio.CancelledError
        finally:
            if not task.done():
                task.cancel()

    async def _renew_lease(self, execution_id: int, new_expiry: datetime) -> None:
        try:
            async with SessionLocal() as db:
                await db.execute(
                    update(JobExecution)
                    .where(
                        JobExecution.id == execution_id,
                        JobExecution.status == ExecutionStatus.RUNNING,
                    )
                    .values(lease_expires_at=new_expiry)
                )
                await db.commit()
        except Exception:
            logger.exception("lease_renew_failed", execution_id=execution_id)

    async def _cancel_requested(self, execution_id: int) -> bool:
        try:
            async with SessionLocal() as db:
                return bool(
                    await db.scalar(
                        select(JobExecution.cancel_requested).where(
                            JobExecution.id == execution_id
                        )
                    )
                )
        except Exception:
            logger.exception("cancel_flag_check_failed", execution_id=execution_id)
            return False

    # ------------------------------------------------------------------
    # Outcome reporting
    # ------------------------------------------------------------------
    async def _report_success(self, execution: JobExecution, result, duration_ms: int) -> None:
        async with SessionLocal() as db:
            ex = await db.get(JobExecution, execution.id)
            if ex is None:
                return
            ex.status = ExecutionStatus.SUCCEEDED
            ex.finished_at = datetime.now(UTC)
            ex.result = result if isinstance(result, dict) else {"value": result}
            ex.lease_expires_at = None
            await self._bump_worker(db, ok=True)
            await db.commit()
        await self._log(
            execution.id,
            LogLevel.INFO,
            f"succeeded in {duration_ms}ms",
        )
        logger.info("execution_succeeded", execution_id=execution.id)

    async def _report_failure(self, execution: JobExecution, exc: Exception) -> str:
        error = f"{type(exc).__name__}: {exc}"[:4000]
        retry = execution.attempt < execution.max_attempts
        async with SessionLocal() as db:
            ex = await db.get(JobExecution, execution.id)
            if ex is None:
                return "failed"
            job = await db.get(Job, ex.job_id)
            if job is None:
                return "failed"
            ex.error = error
            ex.finished_at = None if retry else datetime.now(UTC)
            if retry:
                ex.status = ExecutionStatus.RETRYING
                ex.lease_expires_at = None
                delay = self._retry_delay(job, execution.attempt)
                db.add(
                    OutboxEvent(
                        event_type="task.dispatch",
                        aggregate_id=ex.id,
                        payload={
                            "execution_id": ex.id,
                            "job_id": ex.job_id,
                            "task_type": job.task_type,
                            "payload": ex.payload,
                            "priority": ex.priority,
                            "timeout_seconds": job.timeout_seconds,
                            "attempt": ex.attempt,
                        },
                        # Delayed retry: publisher holds the event until
                        # available_at — exponential backoff, no hot loop.
                        available_at=datetime.now(UTC) + timedelta(seconds=delay),
                    )
                )
            else:
                ex.status = ExecutionStatus.FAILED
                ex.lease_expires_at = None
                from app.models.enums import NotificationType
                from app.services.notification_service import notify

                await notify(
                    db,
                    NotificationType.DLQ,
                    f"Job '{job.name}' failed permanently",
                    f"Execution {ex.id} exhausted {ex.max_attempts} attempts and was "
                    f"dead-lettered to tasks.dlq: {error[:300]}",
                    link="/queues",
                )
            await self._bump_worker(db, ok=False)
            await db.commit()
        outcome = "retrying" if retry else "failed"
        await self._log(execution.id, LogLevel.ERROR, f"{outcome}: {error}")
        logger.warning(
            "execution_failed",
            execution_id=execution.id,
            retry=retry,
            error=error[:200],
        )
        return outcome

    @staticmethod
    def _retry_delay(job, failed_attempt: int) -> int:
        """Exponential backoff: retry_delay * 2^(attempt-1), capped."""
        base = job.retry_delay_seconds or 0
        if base <= 0:
            return 0
        delay = base * (2 ** max(0, failed_attempt - 1))
        return min(delay, settings.max_retry_delay_seconds)

    async def _report_cancelled(self, execution: JobExecution, reason: str) -> None:
        async with SessionLocal() as db:
            ex = await db.get(JobExecution, execution.id)
            if ex is None:
                return
            # Only cancel if still in a cancellable state — a fast handler
            # may have already reported success.
            if ex.status not in (ExecutionStatus.RUNNING, ExecutionStatus.QUEUED):
                await db.commit()
                return
            ex.status = ExecutionStatus.CANCELLED
            ex.finished_at = datetime.now(UTC)
            ex.error = reason[:4000]
            ex.lease_expires_at = None
            await self._bump_worker(db, ok=True)
            await db.commit()
        await self._log(execution.id, LogLevel.WARNING, reason)
        logger.info("execution_cancelled", execution_id=execution.id, reason=reason)

    async def _bump_worker(self, db, *, ok: bool) -> None:
        worker = await db.get(Worker, self.worker_id)
        if worker is None:
            return
        worker.total_processed += 1
        if not ok:
            worker.total_failed += 1

    async def _log(self, execution_id: int, level: LogLevel, message: str) -> None:
        try:
            async with SessionLocal() as db:
                ex = await db.get(JobExecution, execution_id)
                if ex is None:
                    return
                db.add(
                    JobLog(
                        execution_id=execution_id,
                        job_id=ex.job_id,
                        level=level,
                        message=message[:4000],
                    )
                )
                await db.commit()
        except Exception:
            logger.exception("job_log_write_failed", execution_id=execution_id)
