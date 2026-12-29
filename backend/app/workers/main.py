import asyncio
import signal

from app.core.logging import configure_logging, get_logger
from app.workers.runtime import WorkerRuntime

logger = get_logger("worker")


async def run() -> None:
    runtime = WorkerRuntime()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda: asyncio.create_task(runtime.stop()))
    try:
        await runtime.start()
    finally:
        await runtime.stop()


if __name__ == "__main__":
    configure_logging()
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
