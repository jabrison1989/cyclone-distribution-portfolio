"""Persistence mappings for the release catalogue."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from cyclone_distribution.core.time import utc_now
from cyclone_distribution.db.base import Base
from cyclone_distribution.db.types import UtcDateTime


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime(), default=utc_now, onupdate=utc_now, nullable=False
    )


class Product(Timestamped, Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ReleaseChannel(Timestamped, Base):
    __tablename__ = "release_channels"
    __table_args__ = (
        UniqueConstraint("product_id", "channel_key", name="uq_release_channels_product_channel"),
        UniqueConstraint("id", "product_id", name="uq_release_channels_id_product"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    channel_key: Mapped[str] = mapped_column(String(32), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ReleaseChannelPlatform(Timestamped, Base):
    __tablename__ = "release_channel_platforms"
    __table_args__ = (
        UniqueConstraint(
            "channel_id", "platform_key", name="uq_channel_platforms_channel_platform"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel_id: Mapped[int] = mapped_column(
        ForeignKey("release_channels.id", ondelete="RESTRICT"), nullable=False
    )
    platform_key: Mapped[str] = mapped_column(String(32), nullable=False)


class Build(Timestamped, Base):
    __tablename__ = "builds"
    __table_args__ = (
        UniqueConstraint("product_id", "build_id", name="uq_builds_product_build"),
        ForeignKeyConstraint(
            ["channel_id", "product_id"],
            ["release_channels.id", "release_channels.product_id"],
            name="fk_builds_channel_product",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_builds_release_lookup",
            "product_id",
            "channel_id",
            "is_approved",
            "is_active",
            "published_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    channel_id: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    display_version: Mapped[str] = mapped_column(String(96), nullable=False)
    build_id: Mapped[str] = mapped_column(String(128), nullable=False)
    minimum_launcher_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    published_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Package(Timestamped, Base):
    __tablename__ = "packages"
    __table_args__ = (
        UniqueConstraint("build_id", "platform_key", name="uq_packages_build_platform"),
        CheckConstraint("size_bytes >= 0", name="ck_packages_size_nonnegative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    build_id: Mapped[int] = mapped_column(
        ForeignKey("builds.id", ondelete="RESTRICT"), nullable=False
    )
    platform_key: Mapped[str] = mapped_column(String(32), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class PackageImport(Timestamped, Base):
    __tablename__ = "package_imports"
    __table_args__ = (
        UniqueConstraint("package_id", name="uq_package_imports_package"),
        UniqueConstraint(
            "provider", "repository", "artifact_id", name="uq_package_imports_provider_artifact"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("packages.id", ondelete="RESTRICT"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    repository: Mapped[str] = mapped_column(String(255), nullable=False)
    workflow_run_id: Mapped[str] = mapped_column(String(64), nullable=False)
    workflow_name: Mapped[str] = mapped_column(String(255), nullable=False)
    artifact_id: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_revision: Mapped[str] = mapped_column(String(64), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utc_now, nullable=False)
