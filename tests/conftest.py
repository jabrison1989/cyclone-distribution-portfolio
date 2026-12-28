from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from cyclone_distribution.core.config import Settings, get_settings
from cyclone_distribution.db.models import Package
from cyclone_distribution.db.session import get_engine, get_session_factory
from cyclone_distribution.services.seed_service import seed_local

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'cyclone.db'}",
        package_storage_path=tmp_path / "packages",
        temp_path=tmp_path / "temp",
    )


@pytest.fixture
def migrated_settings(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("CYCLONE_DATABASE_URL", settings.database_url)
    get_settings.cache_clear()
    get_engine.cache_clear()
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    yield settings
    get_settings.cache_clear()
    get_engine.cache_clear()


@pytest.fixture
def seeded_settings(migrated_settings: Settings) -> Settings:
    with get_session_factory(migrated_settings)() as session, session.begin():
        seed_local(session)
    return migrated_settings


@pytest.fixture
def seeded_package(seeded_settings: Settings) -> Package:
    with get_session_factory(seeded_settings)() as session:
        return session.scalar(select(Package).where(Package.platform_key == "linux-x86_64"))
