from enum import Enum as PyEnum
from typing import TypeVar

from sqlalchemy import Enum

E = TypeVar("E", bound=PyEnum)


def pg_enum(python_enum: type[E]) -> Enum:
    """SQLAlchemy Enum that stores lowercase member *values* in Postgres
    (e.g. 'pending'), matching what the API serializes — instead of the
    default behavior of storing member names ('PENDING')."""
    return Enum(python_enum, values_callable=lambda e: [m.value for m in e])
