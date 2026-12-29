from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.deps import get_current_user, require_role
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.job import Job
from app.models.schedule import JobSchedule
from app.models.user import User
from app.schemas.job import (
    Page,
    PageMeta,
    ScheduleCreate,
    ScheduleListItem,
    ScheduleOut,
    ScheduleUpdate,
)
from app.services import job_service, schedule_service

router = APIRouter(tags=["schedules"])
operator = require_role(UserRole.ADMIN, UserRole.OPERATOR)


def _schedule_or_404(sched: JobSchedule | None) -> JobSchedule:
    if sched is None:
        raise NotFoundError("Schedule not found")
    return sched


async def _job_or_404(db: AsyncSession, job_id: int) -> Job:
    job = await job_service.get_job(db, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    return job


@router.get("/jobs/{job_id}/schedules", response_model=list[ScheduleOut])
async def list_job_schedules(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    await _job_or_404(db, job_id)
    rows = (
        await db.execute(
            select(JobSchedule)
            .where(JobSchedule.job_id == job_id)
            .order_by(JobSchedule.id)
        )
    ).scalars().all()
    return [ScheduleOut.model_validate(s) for s in rows]


@router.post("/jobs/{job_id}/schedules", response_model=ScheduleOut, status_code=201)
async def add_schedule(
    job_id: int,
    data: ScheduleCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(operator),
):
    job = await _job_or_404(db, job_id)
    sched = await schedule_service.create_schedule(db, job, data)
    return ScheduleOut.model_validate(sched)


@router.get("/schedules", response_model=Page)
async def list_schedules(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    enabled: bool | None = None,
):
    """All schedules across jobs, joined with job info for the UI."""
    base = select(JobSchedule).join(Job, JobSchedule.job_id == Job.id)
    count_base = select(func.count(JobSchedule.id)).join(Job, JobSchedule.job_id == Job.id)
    if enabled is not None:
        base = base.where(JobSchedule.enabled == enabled)
        count_base = count_base.where(JobSchedule.enabled == enabled)
    total = (await db.execute(count_base)).scalar_one()
    rows = (
        await db.execute(
            base.options(selectinload(JobSchedule.job))
            # Stable ordering by id: sorting by next_run_at makes rows jump
            # around every time a schedule is enabled/disabled, which reads
            # as "the wrong row changed" in the UI.
            .order_by(JobSchedule.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    data = [
        ScheduleListItem(
            **ScheduleOut.model_validate(s).model_dump(),
            job_name=s.job.name,
            job_status=s.job.status,
            task_type=s.job.task_type,
        )
        for s in rows
    ]
    return Page(data=data, meta=PageMeta(page=page, page_size=page_size, total=total))


@router.patch("/schedules/{schedule_id}", response_model=ScheduleOut)
async def update_schedule(
    schedule_id: int,
    data: ScheduleUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(operator),
):
    sched = _schedule_or_404(await db.get(JobSchedule, schedule_id))
    sched = await schedule_service.update_schedule(db, sched, data)
    return ScheduleOut.model_validate(sched)


@router.delete("/schedules/{schedule_id}", status_code=204)
async def delete_schedule(
    schedule_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(operator),
):
    sched = _schedule_or_404(await db.get(JobSchedule, schedule_id))
    await db.delete(sched)
    await db.commit()
