
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, create_refresh_token, hash_password
from app.models.enums import UserRole
from app.models.user import User


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    return (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    return await db.get(User, user_id)


async def get_user_by_id_locked(db: AsyncSession, user_id: int) -> User | None:
    """Row-locked fetch for refresh-token rotation — serializes concurrent
    refreshes so two requests can't both pass the hash check and mint two
    valid token pairs."""
    return (
        await db.execute(select(User).where(User.id == user_id).with_for_update())
    ).scalar_one_or_none()


async def user_count(db: AsyncSession) -> int:
    return (await db.execute(select(func.count(User.id)))).scalar_one()


async def create_user(db: AsyncSession, email: str, password: str, full_name: str = "") -> User:
    # First registered user becomes admin (bootstrap); later users default to viewer.
    is_first = await user_count(db) == 0
    user = User(
        email=email.lower(),
        hashed_password=hash_password(password),
        full_name=full_name,
        role=UserRole.ADMIN if is_first else UserRole.VIEWER,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


def issue_tokens(user: User) -> tuple[str, str]:
    return create_access_token(str(user.id), user.role.value), create_refresh_token(str(user.id))


async def rotate_refresh_token(db: AsyncSession, user: User) -> tuple[str, str]:
    """Store the new refresh token's hash; rotation happens per refresh."""
    import hashlib

    access, refresh = issue_tokens(user)
    user.refresh_token_hash = hashlib.sha256(refresh.encode()).hexdigest()
    await db.commit()
    return access, refresh
