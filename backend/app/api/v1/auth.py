import hashlib

from fastapi import APIRouter, Depends, Request
from slowapi.errors import RateLimitExceeded  # noqa: F401  (handler registered in main)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.ratelimit import limiter
from app.core.security import decode_token, verify_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginIn, RefreshIn, RegisterIn, TokenOut, UserOut
from app.services import auth_service

_rate_limit = get_settings().auth_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_response(user: User, access: str, refresh: str) -> TokenOut:
    return TokenOut(access_token=access, refresh_token=refresh, user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=201)
@limiter.limit(_rate_limit)
async def register(request: Request, data: RegisterIn, db: AsyncSession = Depends(get_db)):
    existing = await auth_service.get_user_by_email(db, data.email)
    if existing:
        raise ConflictError("Email already registered")
    user = await auth_service.create_user(db, data.email, data.password, data.full_name)
    access, refresh = await auth_service.rotate_refresh_token(db, user)
    return _token_response(user, access, refresh)


@router.post("/login", response_model=TokenOut)
@limiter.limit(_rate_limit)
async def login(request: Request, data: LoginIn, db: AsyncSession = Depends(get_db)):
    user = await auth_service.get_user_by_email(db, data.email)
    if user is None or not verify_password(data.password, user.hashed_password):
        raise UnauthorizedError("Invalid email or password")
    if not user.is_active:
        raise UnauthorizedError("Account disabled")
    access, refresh = await auth_service.rotate_refresh_token(db, user)
    return _token_response(user, access, refresh)


@router.post("/refresh", response_model=TokenOut)
async def refresh(data: RefreshIn, db: AsyncSession = Depends(get_db)):
    payload = decode_token(data.refresh_token)
    if payload is None or payload.get("type") != "refresh":
        raise UnauthorizedError("Invalid refresh token")
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError("Malformed token") from exc
    user = await auth_service.get_user_by_id_locked(db, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")
    # Verify the presented token matches the stored hash (rotation check)
    token_hash = hashlib.sha256(data.refresh_token.encode()).hexdigest()
    if user.refresh_token_hash != token_hash:
        raise UnauthorizedError("Refresh token has been rotated or revoked")
    access, new_refresh = await auth_service.rotate_refresh_token(db, user)
    return _token_response(user, access, new_refresh)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


@router.post("/logout", status_code=204)
async def logout(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    user.refresh_token_hash = None
    await db.commit()
