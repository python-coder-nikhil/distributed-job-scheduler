import asyncio
import signal

from app.broker.publisher import BrokerPublisher
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import SessionLocal
from app.scheduler.engine import scan_due
from app.services import outbox_service, recovery_service

settings = get_settings()
logger = get_logger("scheduler")


async def run() -> None:
    """Scheduler loop: each tick (1) claims due schedules and dispatches
    executions+outbox events atomically, then (2) drains the outbox to
    RabbitMQ with publisher confirms.

    SIGTERM/SIGINT set the stop event so `docker stop`/compose down shut
    the loop down cleanly between ticks instead of being SIGKILLed
    mid-transaction."""
    publisher = BrokerPublisher()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)

    logger.info(
        "scheduler_started",
        poll_interval=settings.scheduler_poll_interval,
        batch_size=settings.scheduler_batch_size,
    )
    while not stop.is_set():
        try:
            async with SessionLocal() as db:
                stats = await scan_due(db)
            if stats["dispatched"]:
                logger.info("dispatched", **stats)
        except Exception:
            logger.exception("scan_failed")

        try:
            async with SessionLocal() as db:
                n = await outbox_service.publish_pending(db, publisher)
            if n:
                logger.info("outbox_published", count=n)
        except Exception:
            logger.exception("outbox_publish_failed")
            try:
                await publisher.close()
            except Exception:
                logger.exception("broker_close_failed")

        try:
            async with SessionLocal() as db:
                await recovery_service.run_recovery(db)
        except Exception:
            logger.exception("recovery_failed")

        try:
            await asyncio.wait_for(stop.wait(), timeout=settings.scheduler_poll_interval)
        except TimeoutError:
            pass

    try:
        await publisher.close()
    except Exception:
        logger.exception("broker_close_failed")
    logger.info("scheduler_stopped")


if __name__ == "__main__":
    configure_logging()
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
