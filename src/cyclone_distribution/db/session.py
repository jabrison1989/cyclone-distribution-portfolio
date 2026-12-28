"""Settings-derived synchronous SQLAlchemy engine and sessions."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from cyclone_distribution.core.config import Settings, get_settings


@lru_cache
def get_engine(database_url: str) -> Engine:
    url = make_url(database_url)
    options: dict[str, object] = {"pool_pre_ping": True}
    if url.drivername.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
    engine = create_engine(database_url, **options)
    if url.drivername.startswith("sqlite"):
        # SQLite disables FK enforcement by default; this only enables declared portable constraints.
        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection: object, connection_record: object) -> None:
            dbapi_connection.execute("PRAGMA foreign_keys=ON")  # type: ignore[attr-defined]
    return engine


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
    active_settings = settings or get_settings()
    return sessionmaker(bind=get_engine(active_settings.database_url), expire_on_commit=False)


def get_session() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
