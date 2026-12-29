"""Transactional outbox: events are written in the same DB transaction as
the state change, then published to RabbitMQ by a drainer that only marks
them published after a broker confirm."""

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.broker.publisher import BrokerPublisher
from app.core.logging import get_logger
from app.models.enums import ExecutionStatus
from app.models.execution import JobExecution
from app.models.outbox import OutboxEvent

logger = get_logger("outbox")


async def claim_unpublished(db: AsyncSession, limit: int = 100) -> list[OutboxEvent]:
    """Claim unpublished outbox events. SKIP LOCKED makes this safe when
    multiple publisher instances run."""
    now = datetime.now(UTC)
    stmt = (
        select(OutboxEvent)
        .where(
            OutboxEvent.published_at.is_(None),
            (OutboxEvent.available_at.is_(None))
            | (OutboxEvent.available_at <= now),
        )
        .order_by(OutboxEvent.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return list((await db.execute(stmt)).scalars().all())


async def publish_pending(db: AsyncSession, publisher: BrokerPublisher, limit: int = 100) -> int:
    """Publish pending outbox events. Returns count published.

    Per-event: publish (confirm) -> mark published_at in same tx as the
    claim. A broker failure leaves the event unpublished for the next tick
    and records the attempt for observability.
    """
    events = await claim_unpublished(db, limit)
    published = 0
    for event in events:
        try:
            await publisher.publish_task(event.payload)
        except Exception as exc:  # broker down / channel error
            event.attempts += 1
            event.last_error = str(exc)[:1000]
            logger.warning("outbox_publish_failed", event_id=event.id, error=str(exc))
            # Don't mark published; stop this batch to avoid hot-looping a
            # dead broker, remaining events retry next tick.
            break
        event.published_at = datetime.now(UTC)
        if event.event_type == "task.dispatch":
            # Broker confirmed — the task is now genuinely queued. Guard on
            # claimable statuses so we never downgrade RUNNING/SUCCEEDED.
            await db.execute(
                update(JobExecution)
                .where(
                    JobExecution.id == event.aggregate_id,
                    JobExecution.status.in_(
                        [ExecutionStatus.PENDING, ExecutionStatus.RETRYING]
                    ),
                )
                .values(
                    status=ExecutionStatus.QUEUED,
                    queued_at=datetime.now(UTC),
                )
            )
        published += 1
    if published:
        await db.commit()
    elif events:
        await db.commit()  # persist attempt counters / last_error
    return published
