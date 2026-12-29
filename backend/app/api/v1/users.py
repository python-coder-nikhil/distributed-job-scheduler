from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_role
from app.core.exceptions import ConflictError, NotFoundError
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.job import Page, PageMeta

router = APIRouter(prefix="/users", tags=["users"])


class UserAdminOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)


@router.get("/", response_model=Page)
async def list_users(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
    page: int = 1,
    page_size: int = 50,
):
    total = (await db.execute(select(func.count(User.id)))).scalar_one()
    rows = (
        await db.execute(
            select(User)
            .order_by(User.id)
            .offset((page - 1) * page_size)
            .limit(min(page_size, 200))
        )
    ).scalars().all()
    return Page(
        data=[UserAdminOut.model_validate(u) for u in rows],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@router.patch("/{user_id}", response_model=UserAdminOut)
async def update_user(
    user_id: int,
    data: UserUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
):
    """Admin-only user management. An admin cannot deactivate or demote
    themselves (prevents lockout)."""
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    if user.id == admin.id and (data.is_active is False or (
        data.role is not None and data.role != UserRole.ADMIN
    )):
        raise ConflictError("You cannot deactivate or demote your own account")
    if data.role is not None:
        user.role = data.role
    if data.is_active is not None:
        user.is_active = data.is_active
    if data.full_name is not None:
        user.full_name = data.full_name
    await db.commit()
    await db.refresh(user)
    return user
