"""RabbitMQ publishing with publisher confirms (aio_pika)."""

import json
from typing import Any

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractRobustConnection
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
        self._channel: AbstractChannel | None = None

    async def connect(self) -> None:
        if self._connection is None:
            self._connection = await aio_pika.connect_robust(self._url)
        if self._channel is None:
            self._channel = await self._connection.channel(publisher_confirms=True)
            from app.broker.topology import declare_topology

            await declare_topology(self._channel)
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
        return max(0, min(QUEUE_MAX_PRIORITY, QUEUE_MAX_PRIORITY - job_priority))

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

    async def queue_stats(self, queue_name: str | None = None) -> dict[str, Any]:
        """Live broker stats for a queue (passive declare — never creates it)."""
        await self.connect()
        assert self._channel is not None
        q = await self._channel.declare_queue(
            queue_name or self._queue_name, passive=True
        )
        result = q.declaration_result
        return {
            "name": q.name,
            "messages": result.message_count if result else 0,
            "consumers": result.consumer_count if result else 0,
        }

    async def dlq_stats(self) -> dict[str, Any]:
        """Stats for the dead-letter queue."""
        await self.connect()
        assert self._channel is not None
        from app.broker.topology import DLQ_QUEUE

        q = await self._channel.declare_queue(DLQ_QUEUE, passive=True)
        result = q.declaration_result
        return {
            "name": DLQ_QUEUE,
            "messages": result.message_count if result else 0,
            "consumers": result.consumer_count if result else 0,
        }

    async def replay_dlq(self, max_messages: int = 1000) -> int:
        """Move dead-lettered messages back onto the tasks queue.

        Each message is republished to `tasks` (preserving priority) and
        acked from the DLQ — effectively a manual retry of poison work.
        """
        import asyncio

        await self.connect()
        assert self._channel is not None
        from app.broker.topology import DLQ_QUEUE

        dlq = await self._channel.declare_queue(DLQ_QUEUE, passive=True)
        replayed = 0
        while replayed < max_messages:
            try:
                message = await asyncio.wait_for(dlq.get(fail=False), timeout=2.0)
            except TimeoutError:
                break
            if message is None:
                break
            await self._channel.default_exchange.publish(
                Message(
                    body=message.body,
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    priority=message.priority or 0,
                    content_type=message.content_type or "application/json",
                ),
                routing_key=self._queue_name,
            )
            await message.ack()
            replayed += 1
        logger.info("dlq_replayed", count=replayed)
        return replayed
