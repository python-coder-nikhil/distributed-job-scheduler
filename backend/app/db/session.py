import os
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

settings = get_settings()

# DB_NULL_POOL=1 is used by the test-suite: pytest-asyncio gives each test its
# own event loop, and pooled asyncpg connections cannot cross loops.
pool_kwargs: dict[str, Any] = (
    {"poolclass": NullPool} if os.getenv("DB_NULL_POOL") else {
        "pool_size": 10,
        "max_overflow": 20,
    }
)

engine = create_async_engine(
    settings.database_url, pool_pre_ping=True, **pool_kwargs
)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
