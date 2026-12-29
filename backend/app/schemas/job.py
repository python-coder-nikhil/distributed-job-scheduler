from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import JobStatus, ScheduleKind


class ScheduleCreate(BaseModel):
    model_config = ConfigDict(validate_default=True)

    kind: ScheduleKind
    run_at: datetime | None = None
    cron_expr: str | None = None
    timezone: str = "UTC"
    enabled: bool = True
    payload_override: dict[str, Any] | None = None

    @field_validator("cron_expr")
    @classmethod
    def validate_cron(cls, v: str | None, info) -> str | None:
        if info.data.get("kind") == ScheduleKind.CRON:
            if not v:
                raise ValueError("cron_expr is required for cron schedules")
            from croniter import croniter  # type: ignore[import-untyped]

            if not croniter.is_valid(v):
                raise ValueError(f"Invalid cron expression: {v}")
        return v

    @field_validator("run_at")
    @classmethod
    def validate_run_at(cls, v: datetime | None, info) -> datetime | None:
        if info.data.get("kind") == ScheduleKind.ONCE and v is None:
            raise ValueError("run_at is required for one-time schedules")
        return v

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(v)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {v}") from exc
        return v


class ScheduleOut(ScheduleCreate):
    id: int
    job_id: int
    next_run_at: datetime | None
    last_run_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ScheduleUpdate(BaseModel):
    """Partial update for an existing schedule. Timing fields are merged
    with current values before recomputing next_run_at."""

    model_config = ConfigDict(validate_default=True)

    kind: ScheduleKind | None = None
    run_at: datetime | None = None
    cron_expr: str | None = None
    timezone: str | None = None
    enabled: bool | None = None
    payload_override: dict[str, Any] | None = None

    @field_validator("cron_expr")
    @classmethod
    def validate_cron(cls, v: str | None) -> str | None:
        if v is not None:
            from croniter import croniter  # type: ignore[import-untyped]

            if not croniter.is_valid(v):
                raise ValueError(f"Invalid cron expression: {v}")
        return v

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str | None) -> str | None:
        if v is not None:
            from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

            try:
                ZoneInfo(v)
            except ZoneInfoNotFoundError as exc:
                raise ValueError(f"Unknown timezone: {v}") from exc
        return v


class ScheduleListItem(ScheduleOut):
    job_name: str
    job_status: JobStatus
    task_type: str


class JobCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    task_type: str = Field(min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=5, ge=1, le=10)
    timeout_seconds: int = Field(default=300, ge=1, le=86400)
    max_retries: int = Field(default=3, ge=0, le=20)
    retry_delay_seconds: int = Field(default=60, ge=0, le=86400)
    status: JobStatus = JobStatus.ACTIVE
    schedules: list[ScheduleCreate] = Field(default_factory=list)


class JobUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    task_type: str | None = Field(default=None, min_length=1, max_length=100)
    payload: dict[str, Any] | None = None
    priority: int | None = Field(default=None, ge=1, le=10)
    timeout_seconds: int | None = Field(default=None, ge=1, le=86400)
    max_retries: int | None = Field(default=None, ge=0, le=20)
    retry_delay_seconds: int | None = Field(default=None, ge=0, le=86400)
    status: JobStatus | None = None


class DependencyCreate(BaseModel):
    depends_on_job_id: int = Field(gt=0)


class DependencyOut(BaseModel):
    id: int
    job_id: int
    depends_on_job_id: int
    depends_on_name: str | None = None

    model_config = {"from_attributes": True}


class JobOut(BaseModel):
    id: int
    name: str
    description: str
    task_type: str
    payload: dict[str, Any]
    priority: int
    timeout_seconds: int
    max_retries: int
    retry_delay_seconds: int
    status: JobStatus
    owner_id: int
    created_at: datetime
    updated_at: datetime
    schedules: list[ScheduleOut] = []
    dependencies: list[DependencyOut] = []

    model_config = {"from_attributes": True}


class JobListItem(BaseModel):
    id: int
    name: str
    task_type: str
    priority: int
    status: JobStatus
    created_at: datetime
    last_execution_at: datetime | None = None
    schedules: list[ScheduleOut] = []

    model_config = {"from_attributes": True}


class ExecutionOut(BaseModel):
    id: int
    job_id: int
    worker_id: str | None
    status: str
    attempt: int
    max_attempts: int
    priority: int
    scheduled_for: datetime | None
    queued_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    cancel_requested: bool = False
    created_at: datetime

    model_config = {"from_attributes": True}


class WorkerOut(BaseModel):
    id: str
    hostname: str
    status: str
    concurrency: int
    active_tasks: int
    max_concurrency: int
    task_handlers: list
    total_processed: int
    total_failed: int
    started_at: datetime
    last_heartbeat_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class LogOut(BaseModel):
    id: int
    execution_id: int
    job_id: int
    level: str
    message: str
    timestamp: datetime

    model_config = {"from_attributes": True}


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int


class Page(BaseModel):
    data: list[Any]
    meta: PageMeta
