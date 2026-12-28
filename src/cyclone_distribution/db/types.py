"""Database types with portable UTC behavior."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.types import TypeDecorator

from cyclone_distribution.core.time import normalize_utc, restore_utc


class UtcDateTime(TypeDecorator[datetime]):
    """UTC DateTime that compensates for SQLite returning naïve values."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: object) -> datetime | None:
        return normalize_utc(value) if value is not None else None

    def process_result_value(self, value: datetime | None, dialect: object) -> datetime | None:
        return restore_utc(value)
