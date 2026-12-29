"""Job dependency management.

A dependency edge `job -> depends_on` means the scheduler only dispatches
`job` after the latest execution of `depends_on` has SUCCEEDED (enforced
in scheduler/engine._deps_satisfied). Cycles are rejected here — a cyclic
graph would deadlock silently at runtime.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.models.dependency import JobDependency
from app.models.job import Job


async def _get_job(db: AsyncSession, job_id: int) -> Job:
    job = await db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    return job


async def creates_cycle(db: AsyncSession, job_id: int, depends_on_id: int) -> bool:
    """True if adding `job_id depends on depends_on_id` closes a cycle.

    Follows depends_on edges starting from depends_on_id; reaching job_id
    means job_id already (transitively) depends on itself.
    """
    seen: set[int] = set()
    stack = [depends_on_id]
    while stack:
        cur = stack.pop()
        if cur == job_id:
            return True
        if cur in seen:
            continue
        seen.add(cur)
        rows = (
            await db.execute(
                select(JobDependency.depends_on_job_id).where(
                    JobDependency.job_id == cur
                )
            )
        ).scalars().all()
        stack.extend(rows)
    return False


async def add_dependency(db: AsyncSession, job_id: int, depends_on_id: int) -> JobDependency:
    if job_id == depends_on_id:
        raise ValidationAppError("A job cannot depend on itself")
    await _get_job(db, job_id)
    await _get_job(db, depends_on_id)

    existing = (
        await db.execute(
            select(JobDependency).where(
                JobDependency.job_id == job_id,
                JobDependency.depends_on_job_id == depends_on_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("Dependency already exists")
    if await creates_cycle(db, job_id, depends_on_id):
        raise ValidationAppError(
            "This dependency would create a cycle — dependent jobs would never run"
        )

    dep = JobDependency(job_id=job_id, depends_on_job_id=depends_on_id)
    db.add(dep)
    await db.commit()
    await db.refresh(dep)
    return dep


async def remove_dependency(db: AsyncSession, job_id: int, depends_on_id: int) -> None:
    dep = (
        await db.execute(
            select(JobDependency).where(
                JobDependency.job_id == job_id,
                JobDependency.depends_on_job_id == depends_on_id,
            )
        )
    ).scalar_one_or_none()
    if dep is None:
        raise NotFoundError("Dependency not found")
    await db.delete(dep)
    await db.commit()
