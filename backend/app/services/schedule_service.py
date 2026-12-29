from datetime import UTC, datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from croniter import croniter  # type: ignore[import-untyped]

if TYPE_CHECKING:
    from app.models.schedule import JobSchedule


def compute_next_run_at(
    kind: str,
    run_at: datetime | None,
    cron_expr: str | None,
    tz_name: str,
) -> datetime | None:
    """Compute the next run timestamp for a schedule (UTC)."""
    tz = ZoneInfo(tz_name)
    if kind == "once":
        if run_at is None:
            return None
        # Normalize to UTC for comparison/storage
        return run_at.astimezone(UTC) if run_at.tzinfo else run_at.replace(tzinfo=UTC)
    if cron_expr:
        base = datetime.now(tz)
        nxt = croniter(cron_expr, base).get_next(datetime)
        return nxt.astimezone(UTC)
    return None


async def create_schedule(db, job, data) -> "JobSchedule":
    """Attach a new schedule to a job and compute its first next_run_at."""
    from app.models.schedule import JobSchedule
    from app.schemas.job import ScheduleCreate

    assert isinstance(data, ScheduleCreate)
    sched = JobSchedule(
        job_id=job.id,
        kind=data.kind,
        run_at=data.run_at,
        cron_expr=data.cron_expr,
        timezone=data.timezone,
        enabled=data.enabled,
        payload_override=data.payload_override,
    )
    sched.next_run_at = compute_next_run_at(
        data.kind.value, data.run_at, data.cron_expr, data.timezone
    )
    db.add(sched)
    await db.commit()
    await db.refresh(sched)
    return sched


async def update_schedule(db, sched: "JobSchedule", data) -> "JobSchedule":
    """Apply a partial schedule update; recompute next_run_at when timing
    fields change or when re-enabling a schedule."""
    from app.schemas.job import ScheduleUpdate

    assert isinstance(data, ScheduleUpdate)
    timing_changed = any(
        getattr(data, f) is not None
        for f in ("kind", "run_at", "cron_expr", "timezone")
    )
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(sched, field, value)
    if data.enabled is False:
        # Disabled schedules have no next run — clear it so the UI doesn't
        # show a stale "next run" timestamp that will never fire.
        sched.next_run_at = None
    elif timing_changed or data.enabled is True:
        sched.next_run_at = compute_next_run_at(
            sched.kind.value, sched.run_at, sched.cron_expr, sched.timezone
        )
    await db.commit()
    await db.refresh(sched)
    return sched
