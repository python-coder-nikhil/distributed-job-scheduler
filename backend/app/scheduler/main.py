import asyncio

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

settings = get_settings()
logger = get_logger("scheduler")


async def run() -> None:
    """Scheduler engine entrypoint.

    Phase 4 will implement: due-schedule scanning with SELECT FOR UPDATE
    SKIP LOCKED, cron evaluation, outbox dispatch, missed-run recovery.
    For now this keeps the service alive so the compose topology is valid.
    """
    logger.info("scheduler_started", poll_interval=settings.scheduler_poll_interval)
    while True:
        await asyncio.sleep(settings.scheduler_poll_interval)  # noqa: ASYNC110 - placeholder loop


if __name__ == "__main__":
    configure_logging()
    asyncio.run(run())
