from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.exceptions import AppError, NotFoundError
from app.db.session import get_db
from app.models.enums import ExecutionStatus
from app.models.execution import JobExecution
from app.models.user import User
from app.models.worker import Worker
from app.schemas.job import ExecutionOut, Page, PageMeta, WorkerOut

executions_router = APIRouter(prefix="/executions", tags=["executions"])
workers_router = APIRouter(prefix="/workers", tags=["workers"])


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
        await db.execute(Worker.__table__.select().limit(page_size).offset((page - 1) * page_size))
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


@queues_router.get("/")
async def list_queues(_: User = Depends(get_current_user)):
    """Live RabbitMQ queue stats (message backlog, consumers)."""
    from app.broker.publisher import TASKS_QUEUE, BrokerPublisher

    try:
        stats = await BrokerPublisher().queue_stats(TASKS_QUEUE)
    except Exception as exc:
        raise AppError(status_code=503, detail="RabbitMQ is unreachable") from exc
    return {"data": [stats]}
