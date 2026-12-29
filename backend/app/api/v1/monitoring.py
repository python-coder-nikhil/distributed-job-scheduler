import asyncio
import json

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, require_role
from app.core.exceptions import AppError, NotFoundError
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.enums import ExecutionStatus, UserRole
from app.models.execution import JobExecution
from app.models.user import User
from app.models.worker import Worker
from app.schemas.job import ExecutionOut, Page, PageMeta, WorkerOut

executions_router = APIRouter(prefix="/executions", tags=["executions"])
workers_router = APIRouter(prefix="/workers", tags=["workers"])

logger = get_logger("monitoring")


@executions_router.get("/", response_model=Page)
async def list_executions(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: ExecutionStatus | None = None,
    job_id: int | None = None,
):
    stmt = select(JobExecution)
    count_stmt = select(func.count(JobExecution.id))
    if status:
        stmt = stmt.where(JobExecution.status == status)
        count_stmt = count_stmt.where(JobExecution.status == status)
    if job_id:
        stmt = stmt.where(JobExecution.job_id == job_id)
        count_stmt = count_stmt.where(JobExecution.job_id == job_id)
    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(
            stmt.order_by(JobExecution.id.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()
    return Page(
        data=[ExecutionOut.model_validate(e) for e in rows],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@executions_router.get("/{execution_id}", response_model=ExecutionOut)
async def get_execution(
    execution_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    ex = await db.get(JobExecution, execution_id)
    if ex is None:
        raise NotFoundError("Execution not found")
    return ex


@workers_router.get("/", response_model=Page)
async def list_workers(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    total = (await db.execute(select(func.count(Worker.id)))).scalar_one()
    rows = (
        await db.execute(
            Worker.__table__.select()
            .order_by(Worker.last_heartbeat_at.desc().nulls_last())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
    ).mappings().all()
    return Page(
        data=[WorkerOut.model_validate(dict(r)) for r in rows],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@workers_router.get("/{worker_id}", response_model=WorkerOut)
async def get_worker(
    worker_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    w = await db.get(Worker, worker_id)
    if w is None:
        raise NotFoundError("Worker not found")
    return w


queues_router = APIRouter(prefix="/queues", tags=["queues"])


summary_router = APIRouter(prefix="/summary", tags=["monitoring"])
logs_router = APIRouter(prefix="/logs", tags=["logs"])
events_router = APIRouter(prefix="/events", tags=["events"])


@summary_router.get("")
async def platform_summary(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Aggregated stats for the dashboard: entity counts, 24h execution
    outcomes, hourly execution trend, worker/queue live state, and the 8
    most recent executions."""
    from datetime import UTC, datetime, timedelta

    from app.broker.publisher import TASKS_QUEUE, BrokerPublisher
    from app.models.enums import JobStatus, WorkerStatus
    from app.models.job import Job

    now = datetime.now(UTC)
    day_ago = now - timedelta(hours=24)

    jobs_by_status: dict[JobStatus, int] = dict(
        (
            await db.execute(
                select(Job.status, func.count(Job.id)).group_by(Job.status)
            )
        ).tuples().all()
    )
    jobs_total = sum(jobs_by_status.values())

    exec_by_status: dict[ExecutionStatus, int] = dict(
        (
            await db.execute(
                select(JobExecution.status, func.count(JobExecution.id)).group_by(
                    JobExecution.status
                )
            )
        ).tuples().all()
    )
    exec_total = sum(exec_by_status.values())

    last_24h_rows = (
        await db.execute(
            select(JobExecution.status, func.count(JobExecution.id))
            .where(JobExecution.created_at >= day_ago)
            .group_by(JobExecution.status)
        )
    ).all()
    last_24h = {k.value: v for k, v in last_24h_rows}

    # Hourly execution counts for the last 24h (for trend charts)
    recent_execs = (
        await db.execute(
            select(JobExecution.created_at)
            .where(JobExecution.created_at >= day_ago)
            .order_by(JobExecution.created_at)
        )
    ).scalars().all()
    buckets: dict[str, int] = {}
    for ts in recent_execs:
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        key = ts.replace(minute=0, second=0, microsecond=0).isoformat()
        buckets[key] = buckets.get(key, 0) + 1
    hourly = []
    for i in range(25):
        hour = (day_ago + timedelta(hours=i)).replace(
            minute=0, second=0, microsecond=0
        )
        hourly.append({"hour": hour.isoformat(), "count": buckets.get(hour.isoformat(), 0)})

    workers_total = (
        await db.execute(select(func.count(Worker.id)))
    ).scalar_one()
    workers_online = (
        await db.execute(
            select(func.count(Worker.id)).where(
                Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY])
            )
        )
    ).scalar_one()

    queue = None
    pub = BrokerPublisher()
    try:
        queue = await pub.queue_stats(TASKS_QUEUE)
    except Exception as exc:
        logger.debug("queue_stats_unavailable", error=str(exc))
    finally:
        await pub.close()

    recent = (
        await db.execute(
            select(JobExecution)
            .order_by(JobExecution.id.desc())
            .limit(8)
        )
    ).scalars().all()

    return {
        "jobs": {
            "total": jobs_total,
            "active": jobs_by_status.get(JobStatus.ACTIVE, 0),
            "paused": jobs_by_status.get(JobStatus.PAUSED, 0),
            "disabled": jobs_by_status.get(JobStatus.DISABLED, 0),
        },
        "executions": {
            "total": exec_total,
            "by_status": {k.value: v for k, v in exec_by_status.items()},
            "last_24h": last_24h,
        },
        "workers": {"total": workers_total, "online": workers_online},
        "queue": queue,
        "hourly": hourly,
        "recent_executions": [ExecutionOut.model_validate(e) for e in recent],
    }


@logs_router.get("/", response_model=Page)
async def list_logs(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    level: str | None = None,
    job_id: int | None = None,
    execution_id: int | None = None,
):
    from app.models.log import JobLog
    from app.schemas.job import LogOut

    stmt = select(JobLog)
    count_stmt = select(func.count(JobLog.id))
    if level:
        stmt = stmt.where(JobLog.level == level)
        count_stmt = count_stmt.where(JobLog.level == level)
    if job_id:
        stmt = stmt.where(JobLog.job_id == job_id)
        count_stmt = count_stmt.where(JobLog.job_id == job_id)
    if execution_id:
        stmt = stmt.where(JobLog.execution_id == execution_id)
        count_stmt = count_stmt.where(JobLog.execution_id == execution_id)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(
            stmt.order_by(JobLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return Page(
        data=[LogOut.model_validate(r) for r in rows],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@executions_router.post("/{execution_id}/cancel", response_model=ExecutionOut)
async def cancel_execution(
    execution_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN, UserRole.OPERATOR)),
):
    """Cancel an execution.

    PENDING/QUEUED/RETRYING -> CANCELLED immediately (the queued message
    becomes a no-op when consumed). RUNNING -> cooperative cancel flag;
    the worker aborts the handler and reports CANCELLED.
    """
    from datetime import UTC, datetime

    from app.core.exceptions import ConflictError
    from app.models.enums import ExecutionStatus as ES

    ex = await db.get(JobExecution, execution_id)
    if ex is None:
        raise NotFoundError("Execution not found")
    if ex.status in (ES.SUCCEEDED, ES.FAILED, ES.CANCELLED, ES.DEAD_LETTERED):
        raise ConflictError("Execution already in a terminal state")
    if ex.status == ES.RUNNING:
        ex.cancel_requested = True
    else:
        ex.status = ES.CANCELLED
        ex.finished_at = datetime.now(UTC)
        ex.cancel_requested = True
    await db.commit()
    await db.refresh(ex)
    return ex


@queues_router.get("/")
async def list_queues_all(_: User = Depends(get_current_user)):
    """Live RabbitMQ stats for tasks + dead-letter queues."""
    from app.broker.publisher import TASKS_QUEUE, BrokerPublisher
    from app.broker.topology import DLQ_QUEUE

    pub = BrokerPublisher()
    try:
        tasks = await pub.queue_stats(TASKS_QUEUE)
        try:
            dlq = await pub.dlq_stats()
        except Exception:
            dlq = {"name": DLQ_QUEUE, "messages": 0, "consumers": 0}
    except Exception as exc:
        raise AppError(status_code=503, detail="RabbitMQ is unreachable") from exc
    finally:
        await pub.close()
    return {"data": [tasks, dlq]}


@events_router.get("")
async def stream_events(
    request: Request,
    _: User = Depends(get_current_user),
):
    """Server-Sent Events stream for live dashboard updates.

    Polls Postgres every 2s and emits a compact snapshot (execution status
    counts, recent executions, worker/queue state) only when it changes —
    works across api/worker/scheduler processes since it reads shared state.
    """
    from app.broker.publisher import TASKS_QUEUE, BrokerPublisher
    from app.db.session import SessionLocal
    from app.models.enums import WorkerStatus

    # One broker connection per SSE client for the life of the stream —
    # creating one per 2s snapshot would churn AMQP connections.
    pub = BrokerPublisher()

    async def snapshot() -> dict:
        async with SessionLocal() as db:
            exec_counts: dict[ExecutionStatus, int] = dict(
                (
                    await db.execute(
                        select(JobExecution.status, func.count(JobExecution.id)).group_by(
                            JobExecution.status
                        )
                    )
                ).tuples().all()
            )
            recent = (
                await db.execute(
                    select(JobExecution)
                    .order_by(JobExecution.id.desc())
                    .limit(8)
                )
            ).scalars().all()
            workers_online = (
                await db.execute(
                    select(func.count(Worker.id)).where(
                        Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY])
                    )
                )
            ).scalar_one()
            workers_total = (
                await db.execute(select(func.count(Worker.id)))
            ).scalar_one()
        queue_msgs = 0
        try:
            stats = await pub.queue_stats(TASKS_QUEUE)
            queue_msgs = stats["messages"]
        except Exception:
            logger.debug("sse_queue_stats_failed")
        return {
            "executions_by_status": {k.value: v for k, v in exec_counts.items()},
            "recent": [
                {
                    "id": e.id,
                    "job_id": e.job_id,
                    "status": e.status.value,
                    "attempt": e.attempt,
                    "finished_at": e.finished_at.isoformat() if e.finished_at else None,
                }
                for e in recent
            ],
            "workers": {"online": workers_online, "total": workers_total},
            "queue_messages": queue_msgs,
        }

    async def gen():
        last_sig = ""
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    data = await snapshot()
                    sig = json.dumps(data, sort_keys=True)
                    if sig != last_sig:
                        last_sig = sig
                        yield f"data: {sig}\n\n"
                    else:
                        yield ": hb\n\n"
                except asyncio.CancelledError:
                    break
                except Exception:
                    logger.exception("sse_snapshot_failed")
                    yield ": error\n\n"
                await asyncio.sleep(2)
        finally:
            await pub.close()

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@queues_router.post("/dlq/replay")
async def replay_dead_letters(
    _: User = Depends(require_role(UserRole.ADMIN, UserRole.OPERATOR)),
):
    """Republish all dead-lettered messages back onto the tasks queue."""
    from app.broker.publisher import BrokerPublisher

    pub = BrokerPublisher()
    try:
        n = await pub.replay_dlq()
    except Exception as exc:
        raise AppError(status_code=503, detail="RabbitMQ is unreachable") from exc
    finally:
        await pub.close()
    return {"replayed": n}
