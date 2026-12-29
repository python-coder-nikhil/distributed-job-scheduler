import enum


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class JobStatus(str, enum.Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    DISABLED = "disabled"


class ScheduleKind(str, enum.Enum):
    ONCE = "once"
    CRON = "cron"


class ExecutionStatus(str, enum.Enum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    RETRYING = "retrying"
    CANCELLED = "cancelled"
    DEAD_LETTERED = "dead_lettered"


class WorkerStatus(str, enum.Enum):
    ONLINE = "online"
    BUSY = "busy"
    STALE = "stale"
    OFFLINE = "offline"


class LogLevel(str, enum.Enum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class NotificationType(str, enum.Enum):
    FAILURE = "failure"
    WORKER_OFFLINE = "worker_offline"
    DLQ = "dlq"
    INFO = "info"
