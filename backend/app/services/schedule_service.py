from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from croniter import croniter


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
