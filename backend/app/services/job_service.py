import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.dependency import JobDependency
from app.models.enums import ExecutionStatus, JobStatus
from app.models.execution import JobExecution
from app.models.job import Job
from app.models.outbox import OutboxEvent
from app.models.schedule import JobSchedule
from app.models.user import User
from app.schemas.job import JobCreate, JobUpdate, ScheduleCreate
from app.services.schedule_service import compute_next_run_at


async def create_job(db: AsyncSession, data: JobCreate, owner: User) -> Job:
    job = Job(
        name=data.name,
        description=data.description,
        task_type=data.task_type,
        payload=data.payload,
        priority=data.priority,
        timeout_seconds=data.timeout_seconds,
        max_retries=data.max_retries,
        retry_delay_seconds=data.retry_delay_seconds,
        status=data.status,
        owner_id=owner.id,
    )
    db.add(job)
    await db.flush()
    for s in data.schedules:
        db.add(_schedule_from(s, job.id))
    await db.commit()
    created = await get_job(db, job.id)
    assert created is not None  # just committed — cannot be missing
    return created


def _schedule_from(s: ScheduleCreate, job_id: int) -> JobSchedule:
    sched = JobSchedule(
        job_id=job_id,
        kind=s.kind,
        run_at=s.run_at,
        cron_expr=s.cron_expr,
        timezone=s.timezone,
        enabled=s.enabled,
        payload_override=s.payload_override,
    )
    sched.next_run_at = compute_next_run_at(s.kind.value, s.run_at, s.cron_expr, s.timezone)
    return sched


async def get_job(db: AsyncSession, job_id: int) -> Job | None:
    job = (
        await db.execute(
            select(Job)
            .where(Job.id == job_id)
            .options(
                selectinload(Job.schedules),
                selectinload(Job.dependencies).selectinload(
                    JobDependency.depends_on_job
                ),
            )
        )
    ).scalar_one_or_none()
    if job is not None:
        for dep in job.dependencies:
            dep.depends_on_name = dep.depends_on_job.name if dep.depends_on_job else None  # type: ignore[attr-defined]
    return job


JOB_SORT_FIELDS = {
    "created_at": Job.created_at,
    "name": Job.name,
    "priority": Job.priority,
    "status": Job.status,
}


async def list_jobs(
    db: AsyncSession,
    *,
    page: int,
    page_size: int,
    q: str | None = None,
    status: JobStatus | None = None,
    task_type: str | None = None,
    priority: int | None = None,
    sort: str = "created_at",
    order: str = "desc",
    created_after: datetime | None = None,
    created_before: datetime | None = None,
) -> tuple[list[Job], int]:
    stmt = select(Job).options(selectinload(Job.schedules))
    count_stmt = select(func.count(Job.id))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(Job.name.ilike(like) | Job.task_type.ilike(like))
        count_stmt = count_stmt.where(Job.name.ilike(like) | Job.task_type.ilike(like))
    if status:
        stmt = stmt.where(Job.status == status)
        count_stmt = count_stmt.where(Job.status == status)
    if task_type:
        stmt = stmt.where(Job.task_type == task_type)
        count_stmt = count_stmt.where(Job.task_type == task_type)
    if priority:
        stmt = stmt.where(Job.priority == priority)
        count_stmt = count_stmt.where(Job.priority == priority)
    if created_after:
        stmt = stmt.where(Job.created_at >= created_after)
        count_stmt = count_stmt.where(Job.created_at >= created_after)
    if created_before:
        stmt = stmt.where(Job.created_at <= created_before)
        count_stmt = count_stmt.where(Job.created_at <= created_before)
    total = (await db.execute(count_stmt)).scalar_one()
    sort_col = JOB_SORT_FIELDS.get(sort, Job.created_at)
    ordering = sort_col.asc() if order == "asc" else sort_col.desc()
    # Secondary sort by id keeps pagination stable when the primary key ties.
    stmt = (
        stmt.order_by(ordering, Job.id.desc() if order == "desc" else Job.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = list((await db.execute(stmt)).scalars().all())

    # Last execution per job — one grouped query for the whole page instead
    # of N+1 lookups. Attached as a plain attribute read by JobListItem.
    if rows:
        last_exec = (
            await db.execute(
                select(JobExecution.job_id, func.max(JobExecution.created_at))
                .where(JobExecution.job_id.in_([j.id for j in rows]))
                .group_by(JobExecution.job_id)
            )
        ).tuples().all()
        last_by_job = dict(last_exec)
        for job in rows:
            job.last_execution_at = last_by_job.get(job.id)  # type: ignore[attr-defined]
    return rows, total


async def update_job(db: AsyncSession, job: Job, data: JobUpdate) -> Job:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(job, field, value)
    await db.commit()
    updated = await get_job(db, job.id)
    assert updated is not None
    return updated


async def delete_job(db: AsyncSession, job: Job) -> None:
    await db.delete(job)
    await db.commit()


async def dispatch_execution(
    db: AsyncSession,
    job: Job,
    *,
    schedule_id: int | None = None,
    scheduled_for: datetime | None = None,
    payload_override: dict | None = None,
) -> JobExecution:
    """Create a PENDING execution + outbox event in ONE transaction.

    The outbox publisher (Phase 4/6) delivers the dispatch message to
    RabbitMQ after commit — no silent loss between DB and broker.
    """
    payload = payload_override if payload_override is not None else job.payload
    execution = JobExecution(
        job_id=job.id,
        schedule_id=schedule_id,
        status=ExecutionStatus.PENDING,
        attempt=0,
        max_attempts=job.max_retries + 1,
        idempotency_key=uuid.uuid4().hex,
        priority=job.priority,
        payload=payload,
        scheduled_for=scheduled_for,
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
    await db.commit()
    await db.refresh(execution)
    return execution


async def cancel_job_executions(db: AsyncSession, job_id: int) -> int:
    """Cancel all non-terminal executions for a job.

    Queued/pending executions are cancelled outright; RUNNING ones get a
    cooperative cancel flag the worker polls and aborts on. Returns count
    of executions affected.
    """
    terminal = {
        ExecutionStatus.SUCCEEDED,
        ExecutionStatus.FAILED,
        ExecutionStatus.CANCELLED,
        ExecutionStatus.DEAD_LETTERED,
    }
    res = await db.execute(
        select(JobExecution).where(
            JobExecution.job_id == job_id,
            JobExecution.status.notin_(terminal),
        )
    )
    count = 0
    for ex in res.scalars():
        if ex.status == ExecutionStatus.RUNNING:
            ex.cancel_requested = True
        else:
            ex.status = ExecutionStatus.CANCELLED
            ex.finished_at = datetime.now(UTC)
        count += 1
    if count:
        await db.commit()
    return count


async def set_job_status(db: AsyncSession, job: Job, status: JobStatus) -> Job:
    job.status = status
    await db.commit()
    updated = await get_job(db, job.id)
    assert updated is not None
    return updated
