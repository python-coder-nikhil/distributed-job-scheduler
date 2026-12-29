from typing import TYPE_CHECKING

from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import pg_enum
from app.models.enums import JobStatus
from app.models.user import TimestampMixin

if TYPE_CHECKING:
    from app.models.dependency import JobDependency
    from app.models.execution import JobExecution
    from app.models.schedule import JobSchedule


class Job(Base, TimestampMixin):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    task_type: Mapped[str] = mapped_column(String(100), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # priority: 1 (highest) .. 10 (lowest)
    priority: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=300, server_default="300")
    max_retries: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    retry_delay_seconds: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    status: Mapped[JobStatus] = mapped_column(
        pg_enum(JobStatus), default=JobStatus.ACTIVE, server_default="active", index=True
    )
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    schedules: Mapped[list["JobSchedule"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    executions: Mapped[list["JobExecution"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    # Outgoing dependency edges: jobs this job depends on.
    dependencies: Mapped[list["JobDependency"]] = relationship(
        foreign_keys="JobDependency.job_id",
        cascade="all, delete-orphan",
    )
