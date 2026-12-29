from fastapi import APIRouter

from app.api.v1 import auth, health, jobs, monitoring

router = APIRouter()
router.include_router(health.router, tags=["health"])
router.include_router(auth.router)
router.include_router(jobs.router)
router.include_router(monitoring.executions_router)
router.include_router(monitoring.workers_router)
