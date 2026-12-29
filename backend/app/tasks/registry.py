"""Task handler registry.

Workers only execute task types registered here — payloads can never
trigger arbitrary code. Handlers are async callables:

    async def handler(payload: dict, execution: JobExecution) -> dict | None

The return value is stored on the execution's `result` column.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.execution import JobExecution

TaskHandler = Callable[[dict, "JobExecution"], Awaitable[dict | None]]

TASK_REGISTRY: dict[str, TaskHandler] = {}


def register_task(name: str):
    """Decorator registering an async handler under `name`."""

    def decorator(fn: TaskHandler) -> TaskHandler:
        if name in TASK_REGISTRY:
            raise ValueError(f"Task handler already registered: {name}")
        TASK_REGISTRY[name] = fn
        return fn

    return decorator


def get_task_handler(name: str) -> TaskHandler:
    try:
        return TASK_REGISTRY[name]
    except KeyError:
        raise ValueError(f"Unknown task type: {name!r}") from None


def registered_task_names() -> list[str]:
    return sorted(TASK_REGISTRY)
