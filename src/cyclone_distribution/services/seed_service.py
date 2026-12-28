"""Explicit local development seed workflow."""

from __future__ import annotations
from datetime import UTC, datetime
from sqlalchemy.orm import Session
from cyclone_distribution.db.models import (
    Build,
    Package,
    Product,
    ReleaseChannel,
    ReleaseChannelPlatform,
)
from cyclone_distribution.models.release import (
    normalize_sha256,
    normalize_version,
    validate_build_id,
    validate_channel_key,
    validate_display_value,
    validate_filename,
    validate_platform_key,
    validate_product_key,
    validate_storage_key,
)
from cyclone_distribution.repositories.release_repository import ReleaseRepository


def seed_catalog(
    session: Session,
    product_key: str = "package-example",
    display_name: str = "Package Example",
) -> None:
    """Provision the known product catalog without inventing releases."""
    repo = ReleaseRepository(session)
    product_key = validate_product_key(product_key)
    display_name = validate_display_value(display_name, "display_name")
    product = repo.get_product_any(product_key)
    if product is None:
        product = Product(product_key=product_key, display_name=display_name, is_active=True)
        repo.add(product)
        session.flush()
    else:
        product.display_name, product.is_active = display_name, True
    channel = repo.get_channel_any(product.id, "demo")
    if channel is None:
        channel = ReleaseChannel(
            product_id=product.id, channel_key="demo", display_name="Demo", is_active=True
        )
        repo.add(channel)
        session.flush()
    else:
        channel.display_name, channel.is_active = "Demo", True
    for platform in ("linux-x86_64", "windows-x86_64"):
        if repo.get_channel_platform(channel.id, platform) is None:
            repo.add(ReleaseChannelPlatform(channel_id=channel.id, platform_key=platform))


def seed_local(session: Session) -> None:
    """Insert/update deterministic local metadata without package files."""
    seed_catalog(session)
    session.flush()
    repo = ReleaseRepository(session)
    product = repo.get_product_any("package-example")
    assert product is not None
    channels: dict[str, ReleaseChannel] = {}
    for key, display_name in (("demo", "Demo"), ("stable", "Stable")):
        validate_channel_key(key)
        channel = repo.get_channel_any(product.id, key)
        if channel is None:
            channel = ReleaseChannel(
                product_id=product.id, channel_key=key, display_name=display_name, is_active=True
            )
            repo.add(channel)
            session.flush()
        else:
            channel.display_name, channel.is_active = display_name, True
        channels[key] = channel
    build_id = validate_build_id("abcdef123456")
    values = {
        "product_id": product.id,
        "channel_id": channels["demo"].id,
        "version": normalize_version("0.1.9"),
        "display_version": validate_display_value("v0.1.9-demo", "display version"),
        "build_id": build_id,
        "minimum_launcher_version": normalize_version("0.1.0"),
        "published_at": datetime(2026, 7, 13, 15, 0, tzinfo=UTC),
        "is_approved": True,
        "is_active": True,
    }
    build = repo.get_build_any(product.id, build_id)
    if build is None:
        build = Build(**values)
        repo.add(build)
        session.flush()
    else:
        for name, value in values.items():
            setattr(build, name, value)
    package_rows = (
        (
            "linux-x86_64",
            "package-example-linux-x86_64.tar.gz",
            "package-example/demo/0.1.9/package-example-linux-x86_64.tar.gz",
            "a" * 64,
            123456789,
            "application/gzip",
        ),
        (
            "windows-x86_64",
            "package-example-windows-x86_64.zip",
            "package-example/demo/0.1.9/package-example-windows-x86_64.zip",
            "b" * 64,
            123456790,
            "application/zip",
        ),
    )
    for platform, filename, storage_key, sha256, size_bytes, content_type in package_rows:
        package_values = {
            "build_id": build.id,
            "platform_key": validate_platform_key(platform),
            "filename": validate_filename(filename),
            "storage_key": validate_storage_key(storage_key),
            "sha256": normalize_sha256(sha256),
            "size_bytes": size_bytes,
            "content_type": validate_display_value(content_type, "content type"),
            "is_available": True,
        }
        package = repo.get_package_any(build.id, platform)
        if package is None:
            repo.add(Package(**package_values))
        else:
            for name, value in package_values.items():
                setattr(package, name, value)
