"""RabbitMQ publishing with publisher confirms (aio_pika)."""

import json
from typing import Any

import aio_pika
from aio_pika.abc import AbstractRobustChannel, AbstractRobustConnection
from aio_pika.message import Message

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("broker")

TASKS_QUEUE = "tasks"
QUEUE_MAX_PRIORITY = 10


class BrokerPublisher:
    """Publishes task-dispatch messages to RabbitMQ.

    Uses a robust connection (auto-reconnect) and publisher confirms:
    `channel.publish()` only returns after the broker acknowledges the
    message, so a returned publish means the broker has it.
    """

    def __init__(self, url: str | None = None, queue: str = TASKS_QUEUE):
        self._url = url or get_settings().rabbitmq_url
        self._queue_name = queue
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractRobustChannel | None = None

    async def connect(self) -> None:
        if self._connection is None:
            self._connection = await aio_pika.connect_robust(self._url)
        if self._channel is None:
            self._channel = await self._connection.channel(publisher_confirms=True)
            await self._channel.declare_queue(
                self._queue_name,
                durable=True,
                arguments={"x-max-priority": QUEUE_MAX_PRIORITY},
            )
        logger.info("broker_connected", queue=self._queue_name)

    async def close(self) -> None:
        if self._channel:
            await self._channel.close()
        if self._connection:
            await self._connection.close()
        self._channel = self._connection = None

    @staticmethod
    def _to_mq_priority(job_priority: int) -> int:
        # Job priority 1 (highest) .. 10 (lowest) -> MQ priority 9 .. 0
        return max(0, QUEUE_MAX_PRIORITY - 1 - (job_priority - 1))

    async def publish_task(self, payload: dict[str, Any]) -> None:
        """Publish one dispatch message. Raises on broker failure — caller
        decides retry policy (outbox keeps it unpublished)."""
        await self.connect()
        assert self._channel is not None
        body = json.dumps(payload).encode()
        message = Message(
            body=body,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            priority=self._to_mq_priority(int(payload.get("priority", 5))),
            content_type="application/json",
            message_id=str(payload.get("execution_id", "")),
        )
        await self._channel.default_exchange.publish(
            message, routing_key=self._queue_name
        )
        logger.debug("task_published", execution_id=payload.get("execution_id"))

    async def queue_stats(self, queue: str | None = None) -> dict[str, Any]:
        """Live broker stats for a queue (passive declare — never creates it)."""
        await self.connect()
        assert self._channel is not None
        queue = await self._channel.declare_queue(queue or self._queue_name, passive=True)
        result = queue.declaration_result
        return {
            "name": queue.name,
            "messages": result.message_count,
            "consumers": result.consumer_count,
        }
