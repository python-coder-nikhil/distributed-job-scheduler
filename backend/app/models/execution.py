from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import pg_enum
from app.models.enums import ExecutionStatus
from app.models.user import TimestampMixin

if TYPE_CHECKING:
    from app.models.job import Job


class JobExecution(Base, TimestampMixin):
    __tablename__ = "job_executions"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    schedule_id: Mapped[int | None] = mapped_column(
        ForeignKey("job_schedules.id", ondelete="SET NULL"), nullable=True
    )
    worker_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    status: Mapped[ExecutionStatus] = mapped_column(
        pg_enum(ExecutionStatus),
        default=ExecutionStatus.PENDING,
        server_default="pending",
        index=True,
    )
    attempt: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    priority: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    payload: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    error: Mapped[str | None] = mapped_column(String(4000), nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Cooperative cancellation: set by the API; the worker checks it before
    # and during handler execution.
    cancel_requested: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )

    job: Mapped["Job"] = relationship(back_populates="executions")
