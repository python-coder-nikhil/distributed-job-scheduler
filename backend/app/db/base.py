from datetime import UTC, datetime

from sqlalchemy.orm import DeclarativeBase


def utcnow() -> datetime:
    """Timezone-aware UTC now — for Python-side column defaults on
    DateTime(timezone=True) columns (datetime.utcnow is naive + deprecated)."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass
