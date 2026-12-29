"""Built-in task handlers. Importing this module registers them."""

import asyncio

from app.core.logging import get_logger
from app.tasks.registry import register_task

logger = get_logger("tasks")

_MAX_SLEEP = 300


@register_task("noop")
async def noop(payload: dict, execution) -> dict:
    return {"ok": True}


@register_task("echo")
async def echo(payload: dict, execution) -> dict:
    return {"echo": payload}


@register_task("sleep")
async def sleep(payload: dict, execution) -> dict:
    seconds = min(float(payload.get("seconds", 1)), _MAX_SLEEP)
    await asyncio.sleep(seconds)
    return {"slept": seconds}


@register_task("fail")
async def fail(payload: dict, execution) -> dict:
    raise RuntimeError(str(payload.get("message", "task failed")))
