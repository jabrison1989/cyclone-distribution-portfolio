from __future__ import annotations

from sqlalchemy import select

from cyclone_distribution.db.models import Build, Package, Product
from cyclone_distribution.db.session import get_session_factory
from cyclone_distribution.repositories.release_repository import ReleaseRepository
from cyclone_distribution.services.errors import PackageNotFound, ReleaseNotFound
from cyclone_distribution.services.release_service import ReleaseService
from cyclone_distribution.services.seed_service import seed_catalog


def test_selects_seeded_release_and_normalizes_sqlite_timestamp(seeded_settings) -> None:
    with get_session_factory(seeded_settings)() as session:
        product, build, package = ReleaseService(ReleaseRepository(session)).latest_release(
            "package-example", "demo", "linux-x86_64", "0.1.0"
        )
        assert product.product_key == "package-example"
        assert package.platform_key == "linux-x86_64"
        assert build.published_at.tzinfo is not None


def test_returns_minimum_for_old_launcher_and_rejects_missing_package(seeded_settings) -> None:
    with get_session_factory(seeded_settings)() as session:
        service = ReleaseService(ReleaseRepository(session))
        _, build, _ = service.latest_release("package-example", "demo", "linux-x86_64", "0.0.1")
        assert build.minimum_launcher_version == "0.1.0"
    with get_session_factory(seeded_settings)() as session, session.begin():
        session.scalar(select(Package).where(Package.platform_key == "linux-x86_64")).is_available = False
    with get_session_factory(seeded_settings)() as session:
        try:
            ReleaseService(ReleaseRepository(session)).latest_release("package-example", "demo", "linux-x86_64", "0.1.0")
        except PackageNotFound:
            pass
        else:
            raise AssertionError("unavailable package was selected")


def test_ignores_unapproved_build(seeded_settings) -> None:
    with get_session_factory(seeded_settings)() as session, session.begin():
        session.scalar(select(Build)).is_approved = False
    with get_session_factory(seeded_settings)() as session:
        try:
            ReleaseService(ReleaseRepository(session)).latest_release("package-example", "demo", "linux-x86_64", "0.1.0")
        except ReleaseNotFound:
            pass
        else:
            raise AssertionError("unapproved build was selected")


def test_seed_catalog_supports_custom_products(migrated_settings) -> None:
    with get_session_factory(migrated_settings)() as session, session.begin():
        seed_catalog(session, "other-product", "Another Product")
        seed_catalog(session, "other-product", "Another Product")
        product = session.scalar(select(Product).where(Product.product_key == "other-product"))
        assert product.display_name == "Another Product"
        assert session.scalar(select(Build)) is None
