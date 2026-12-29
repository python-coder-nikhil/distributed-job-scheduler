from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, require_role
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.db.session import get_db
from app.models.enums import ExecutionStatus, JobStatus, UserRole
from app.models.execution import JobExecution
from app.models.job import Job
from app.models.user import User
from app.schemas.job import (
    ExecutionOut,
    JobCreate,
    JobListItem,
    JobOut,
    JobUpdate,
    Page,
    PageMeta,
)
from app.services import job_service

router = APIRouter(prefix="/jobs", tags=["jobs"])
operator = require_role(UserRole.ADMIN, UserRole.OPERATOR)


def _job_or_404(job: Job | None) -> Job:
    if job is None:
        raise NotFoundError("Job not found")
    return job


@router.post("/", response_model=JobOut, status_code=201)
async def create_job(
    data: JobCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(operator),
):
    return await job_service.create_job(db, data, user)


@router.get("/", response_model=Page)
async def list_jobs(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    status: JobStatus | None = None,
    task_type: str | None = None,
    priority: int | None = Query(None, ge=1, le=10),
    sort: str = Query("created_at", pattern="^(created_at|name|priority|status)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    created_after: datetime | None = None,
    created_before: datetime | None = None,
):
    rows, total = await job_service.list_jobs(
        db,
        page=page,
        page_size=page_size,
        q=q,
        status=status,
        task_type=task_type,
        priority=priority,
        sort=sort,
        order=order,
        created_after=created_after,
        created_before=created_before,
    )
    return Page(
        data=[JobListItem.model_validate(j) for j in rows],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@router.get("/{job_id}", response_model=JobOut)
async def get_job(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return _job_or_404(await job_service.get_job(db, job_id))


@router.patch("/{job_id}", response_model=JobOut)
async def update_job(
    job_id: int,
    data: JobUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(operator),
):
    job = _job_or_404(await job_service.get_job(db, job_id))
    return await job_service.update_job(db, job, data)


@router.delete("/{job_id}", status_code=204)
async def delete_job(job_id: int, db: AsyncSession = Depends(get_db), _: User = Depends(operator)):
    job = _job_or_404(await job_service.get_job(db, job_id))
    await job_service.delete_job(db, job)


@router.post("/{job_id}/execute", response_model=ExecutionOut, status_code=201)
async def execute_now(job_id: int, db: AsyncSession = Depends(get_db), _: User = Depends(operator)):
    job = _job_or_404(await job_service.get_job(db, job_id))
    if job.status != JobStatus.ACTIVE:
        raise ConflictError("Job is not active")
    return await job_service.dispatch_execution(db, job)


@router.post("/{job_id}/cancel", response_model=dict)
async def cancel_job(job_id: int, db: AsyncSession = Depends(get_db), _: User = Depends(operator)):
    job = _job_or_404(await job_service.get_job(db, job_id))
    count = await job_service.cancel_job_executions(db, job.id)
    return {"cancelled": count}


@router.post("/{job_id}/pause", response_model=JobOut)
async def pause_job(job_id: int, db: AsyncSession = Depends(get_db), _: User = Depends(operator)):
    job = _job_or_404(await job_service.get_job(db, job_id))
    if job.status == JobStatus.DISABLED:
        raise ConflictError("Disabled jobs cannot be paused")
    return await job_service.set_job_status(db, job, JobStatus.PAUSED)


@router.post("/{job_id}/resume", response_model=JobOut)
async def resume_job(job_id: int, db: AsyncSession = Depends(get_db), _: User = Depends(operator)):
    job = _job_or_404(await job_service.get_job(db, job_id))
    if job.status == JobStatus.DISABLED:
        raise ConflictError("Disabled jobs cannot be resumed; re-enable via PATCH")
    return await job_service.set_job_status(db, job, JobStatus.ACTIVE)


@router.post("/{job_id}/retry", response_model=ExecutionOut, status_code=201)
async def retry_job(job_id: int, db: AsyncSession = Depends(get_db), _: User = Depends(operator)):
    job = _job_or_404(await job_service.get_job(db, job_id))
    last = (
        await db.execute(
            select(JobExecution)
            .where(JobExecution.job_id == job.id)
            .order_by(JobExecution.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if last is None or last.status not in (ExecutionStatus.FAILED, ExecutionStatus.DEAD_LETTERED):
        raise ValidationAppError("No failed execution to retry")
    return await job_service.dispatch_execution(db, job)


@router.get("/{job_id}/executions", response_model=Page)
async def job_executions(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    _job_or_404(await job_service.get_job(db, job_id))
    total = (
        await db.execute(
            select(JobExecution.id).where(JobExecution.job_id == job_id)
        )
    ).all()
    rows = (
        await db.execute(
            select(JobExecution)
            .where(JobExecution.job_id == job_id)
            .order_by(JobExecution.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return Page(
        data=[ExecutionOut.model_validate(e) for e in rows],
        meta=PageMeta(page=page, page_size=page_size, total=len(total)),
    )
