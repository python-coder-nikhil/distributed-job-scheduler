from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    return {"status": "ok", "version": "0.1.0"}


@router.get("/health/ready")
async def ready(db: AsyncSession = Depends(get_db)) -> dict:
    """Readiness probe: verifies postgres, rabbitmq and redis connectivity."""
    settings = get_settings()
    checks: dict[str, str] = {}

    try:
        await db.execute(text("SELECT 1"))
        checks["postgres"] = "up"
    except Exception:
        checks["postgres"] = "down"

    try:
        from app.broker.publisher import BrokerPublisher

        pub = BrokerPublisher()
        try:
            await pub.queue_stats()
        finally:
            await pub.close()
        checks["rabbitmq"] = "up"
    except Exception:
        checks["rabbitmq"] = "down"

    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url(settings.redis_url)
        try:
            await r.ping()
            checks["redis"] = "up"
        finally:
            await r.aclose()
    except Exception:
        checks["redis"] = "down"

    all_up = all(v == "up" for v in checks.values())
    return {
        "status": "ready" if all_up else "degraded",
        "environment": settings.environment,
        "checks": checks,
    }
