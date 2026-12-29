from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    return {"status": "ok", "version": "0.1.0"}


@router.get("/health/ready")
async def ready() -> dict:
    # TODO(phase 3+): check postgres, rabbitmq, redis connectivity
    settings = get_settings()
    return {"status": "ready", "environment": settings.environment}
