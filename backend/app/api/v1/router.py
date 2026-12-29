from fastapi import APIRouter

from app.api.v1 import auth, health, jobs, monitoring, notifications, schedules, system, users

router = APIRouter()
router.include_router(health.router, tags=["health"])
router.include_router(auth.router)
router.include_router(jobs.router)
router.include_router(schedules.router)
router.include_router(monitoring.executions_router)
router.include_router(monitoring.workers_router)
router.include_router(monitoring.queues_router)
router.include_router(monitoring.summary_router)
router.include_router(monitoring.logs_router)
router.include_router(monitoring.events_router)
router.include_router(system.router)
router.include_router(notifications.router)
router.include_router(users.router)
