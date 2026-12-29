import asyncio
import socket

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

settings = get_settings()
logger = get_logger("worker")


async def run() -> None:
    """Worker entrypoint.

    Phase 5 will implement: RabbitMQ consumption, task registry dispatch,
    heartbeats, execution status reporting, lease management.
    """
    worker_id = f"{socket.gethostname()}-{id(object()) & 0xFFFF:x}"
    logger.info(
        "worker_started",
        worker_id=worker_id,
        concurrency=settings.worker_concurrency,
    )
    while True:
        await asyncio.sleep(30)  # noqa: ASYNC110 - placeholder loop


if __name__ == "__main__":
    configure_logging()
    asyncio.run(run())
