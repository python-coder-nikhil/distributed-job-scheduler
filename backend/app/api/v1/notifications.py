from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.notification import Notification
from app.models.user import User

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    id: int
    type: str
    title: str
    message: str
    link: str | None
    read: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationsResponse(BaseModel):
    data: list[NotificationOut]
    unread_count: int


def _visible(user: User):
    return or_(Notification.user_id.is_(None), Notification.user_id == user.id)


@router.get("", response_model=NotificationsResponse)
async def list_notifications(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
):
    unread = (
        await db.execute(
            select(func.count(Notification.id)).where(
                _visible(user), Notification.read_at.is_(None)
            )
        )
    ).scalar_one()
    rows = (
        await db.execute(
            select(Notification)
            .where(_visible(user))
            .order_by(Notification.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return NotificationsResponse(
        data=[
            NotificationOut(
                id=n.id,
                type=n.type.value,
                title=n.title,
                message=n.message,
                link=n.link,
                read=n.read_at is not None,
                created_at=n.created_at,
            )
            for n in rows
        ],
        unread_count=unread,
    )


@router.post("/{notification_id}/read", status_code=204)
async def mark_read(
    notification_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    res = await db.execute(
        update(Notification)
        .where(
            Notification.id == notification_id,
            _visible(user),
            Notification.read_at.is_(None),
        )
        .values(read_at=func.now())
    )
    if res.rowcount == 0:
        exists = await db.get(Notification, notification_id)
        if exists is None or not (
            exists.user_id is None or exists.user_id == user.id
        ):
            raise NotFoundError("Notification not found")
    await db.commit()


@router.post("/read-all", status_code=204)
async def mark_all_read(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await db.execute(
        update(Notification)
        .where(_visible(user), Notification.read_at.is_(None))
        .values(read_at=func.now())
    )
    await db.commit()
