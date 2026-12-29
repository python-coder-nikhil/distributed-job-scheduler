"""Notification fan-out. `user_id=None` broadcasts to every user."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.enums import NotificationType
from app.models.notification import Notification

logger = get_logger("notifications")


async def notify(
    db: AsyncSession,
    ntype: NotificationType,
    title: str,
    message: str = "",
    link: str | None = None,
    user_id: int | None = None,
) -> Notification:
    n = Notification(
        user_id=user_id,
        type=ntype,
        title=title[:255],
        message=message[:4000],
        link=link,
    )
    db.add(n)
    await db.flush()
    logger.info("notification_created", type=ntype.value, title=title)
    return n
