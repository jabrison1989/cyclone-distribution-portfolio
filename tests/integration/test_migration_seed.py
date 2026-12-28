from __future__ import annotations

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from cyclone_distribution.db.models import Build, Package, Product, ReleaseChannelPlatform
from cyclone_distribution.db.session import get_session_factory
from cyclone_distribution.services.seed_service import seed_catalog, seed_local


def test_catalog_seed_is_idempotent_and_does_not_invent_releases(migrated_settings) -> None:
    with get_session_factory(migrated_settings)() as session, session.begin():
        seed_catalog(session)
        seed_catalog(session)
    with get_session_factory(migrated_settings)() as session:
        assert session.scalar(select(func.count()).select_from(Product)) == 1
        assert session.scalar(select(func.count()).select_from(ReleaseChannelPlatform)) == 2
        assert session.scalar(select(func.count()).select_from(Build)) == 0
        assert session.scalar(select(func.count()).select_from(Package)) == 0


def test_seed_is_idempotent(seeded_settings) -> None:
    with get_session_factory(seeded_settings)() as session, session.begin():
        seed_local(session)
    with get_session_factory(seeded_settings)() as session:
        assert session.scalar(select(func.count()).select_from(Build)) == 1
        assert session.scalar(select(func.count()).select_from(Package)) == 2


def test_migration_downgrade_and_reupgrade(settings, monkeypatch) -> None:
    monkeypatch.setenv("CYCLONE_DATABASE_URL", settings.database_url)
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    command.downgrade(config, "-1")
    command.upgrade(config, "head")
