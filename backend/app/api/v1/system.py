import platform
from importlib.metadata import version as pkg_version

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.deps import require_role
from app.models.enums import UserRole
from app.models.user import User

router = APIRouter(prefix="/settings", tags=["settings"])


def _pkg(pkg: str) -> str:
    try:
        return pkg_version(pkg)
    except Exception:
        return "unknown"


@router.get("")
async def get_system_settings(_: User = Depends(require_role(UserRole.ADMIN))):
    """Read-only view of runtime configuration (non-secret values only)
    and component versions. Secrets are never exposed."""
    s = get_settings()
    return {
        "environment": s.environment,
        "services": {
            "api": _pkg("fastapi"),
            "python": platform.python_version(),
        },
        "auth": {
            "access_token_expire_minutes": s.access_token_expire_minutes,
            "refresh_token_expire_days": s.refresh_token_expire_days,
            "rate_limit": s.auth_rate_limit,
        },
        "scheduler": {
            "poll_interval_seconds": s.scheduler_poll_interval,
            "batch_size": s.scheduler_batch_size,
            "execution_lease_seconds": s.execution_lease_seconds,
            "max_retry_delay_seconds": s.max_retry_delay_seconds,
        },
        "worker": {
            "concurrency": s.worker_concurrency,
            "heartbeat_interval_seconds": s.worker_heartbeat_interval,
        },
        "endpoints": {
            "postgres": s.database_url.split("@")[-1],
            "rabbitmq": s.rabbitmq_url.split("@")[-1],
            "redis": s.redis_url.split("@")[-1].split("/")[0],
        },
    }
