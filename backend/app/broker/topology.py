"""RabbitMQ topology: tasks queue + dead-letter plumbing.

Layout:
    default exchange ──routing_key=tasks──▶ tasks (durable, priority)
    tasks --(reject/TTL)--> djs.dlx (direct) ──routing_key=tasks.dlq──▶ tasks.dlq

Messages that are nacked without requeue (terminal failures, poison
payloads) or expire land in tasks.dlq for inspection and replay.
"""

import aio_pika
from aio_pika.abc import AbstractChannel, Arguments

from app.broker.publisher import QUEUE_MAX_PRIORITY, TASKS_QUEUE

DLX_EXCHANGE = "djs.dlx"
DLQ_QUEUE = "tasks.dlq"
DLQ_ROUTING_KEY = "tasks.dlq"

TASKS_QUEUE_ARGS: Arguments = {
    "x-max-priority": QUEUE_MAX_PRIORITY,
    "x-dead-letter-exchange": DLX_EXCHANGE,
    "x-dead-letter-routing-key": DLQ_ROUTING_KEY,
}


async def declare_topology(channel: AbstractChannel) -> None:
    """Idempotent declaration of exchange, DLQ and tasks queue.

    NOTE: changing args on an existing queue fails with PRECONDITION_FAILED;
    the queue must be deleted once when the topology changes.
    """
    await channel.declare_exchange(
        DLX_EXCHANGE, aio_pika.ExchangeType.DIRECT, durable=True
    )
    dlq = await channel.declare_queue(DLQ_QUEUE, durable=True)
    await dlq.bind(DLX_EXCHANGE, routing_key=DLQ_ROUTING_KEY)
    await channel.declare_queue(
        TASKS_QUEUE, durable=True, arguments=TASKS_QUEUE_ARGS
    )
