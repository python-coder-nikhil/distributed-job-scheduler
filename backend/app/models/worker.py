from datetime import datetime

from sqlalchemy import JSON, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import pg_enum
from app.models.enums import WorkerStatus
from app.models.user import TimestampMixin


class Worker(Base, TimestampMixin):
    __tablename__ = "workers"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)  # hostname-pid-uuid
    hostname: Mapped[str] = mapped_column(String(255))
    pid: Mapped[int] = mapped_column()
    status: Mapped[WorkerStatus] = mapped_column(
        pg_enum(WorkerStatus), default=WorkerStatus.ONLINE, server_default="online", index=True
    )
    concurrency: Mapped[int] = mapped_column(default=4, server_default="4")
    active_tasks: Mapped[int] = mapped_column(default=0, server_default="0")
    max_concurrency: Mapped[int] = mapped_column(default=4, server_default="4")
    task_handlers: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    total_processed: Mapped[int] = mapped_column(default=0, server_default="0")
    total_failed: Mapped[int] = mapped_column(default=0, server_default="0")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, server_default=func.now()
    )
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
