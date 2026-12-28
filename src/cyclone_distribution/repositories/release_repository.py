"""SQLAlchemy queries for release discovery and local seed data."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from cyclone_distribution.db.models import (
    Build,
    Package,
    PackageImport,
    Product,
    ReleaseChannel,
    ReleaseChannelPlatform,
)


class ReleaseRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_active_product(self, product_key: str) -> Product | None:
        return self.session.scalar(
            select(Product).where(Product.product_key == product_key, Product.is_active.is_(True))
        )

    def get_active_channel(self, product_id: int, channel_key: str) -> ReleaseChannel | None:
        return self.session.scalar(
            select(ReleaseChannel).where(
                ReleaseChannel.product_id == product_id,
                ReleaseChannel.channel_key == channel_key,
                ReleaseChannel.is_active.is_(True),
            )
        )

    def get_latest_approved_build(self, product_id: int, channel_id: int) -> Build | None:
        return self.session.scalar(
            select(Build)
            .where(
                Build.product_id == product_id,
                Build.channel_id == channel_id,
                Build.is_approved.is_(True),
                Build.is_active.is_(True),
            )
            .order_by(Build.published_at.desc(), Build.id.desc())
            .limit(1)
        )

    def get_available_package(self, build_id: int, platform_key: str) -> Package | None:
        return self.session.scalar(
            select(Package).where(
                Package.build_id == build_id,
                Package.platform_key == platform_key,
                Package.is_available.is_(True),
            )
        )

    def get_product_any(self, product_key: str) -> Product | None:
        return self.session.scalar(select(Product).where(Product.product_key == product_key))

    def get_channel_any(self, product_id: int, channel_key: str) -> ReleaseChannel | None:
        return self.session.scalar(
            select(ReleaseChannel).where(
                ReleaseChannel.product_id == product_id, ReleaseChannel.channel_key == channel_key
            )
        )

    def get_build_any(self, product_id: int, build_id: str) -> Build | None:
        return self.session.scalar(
            select(Build).where(Build.product_id == product_id, Build.build_id == build_id)
        )

    def get_approved_build(self, product_id: int, channel_id: int, build_id: str) -> Build | None:
        return self.session.scalar(
            select(Build).where(
                Build.product_id == product_id,
                Build.channel_id == channel_id,
                Build.build_id == build_id,
                Build.is_approved.is_(True),
                Build.is_active.is_(True),
            )
        )

    def get_package_any(self, build_id: int, platform_key: str) -> Package | None:
        return self.session.scalar(
            select(Package).where(
                Package.build_id == build_id, Package.platform_key == platform_key
            )
        )

    def get_required_platforms(self, channel_id: int) -> tuple[str, ...]:
        return tuple(
            self.session.scalars(
                select(ReleaseChannelPlatform.platform_key)
                .where(ReleaseChannelPlatform.channel_id == channel_id)
                .order_by(ReleaseChannelPlatform.platform_key)
            )
        )

    def get_channel_platform(
        self, channel_id: int, platform_key: str
    ) -> ReleaseChannelPlatform | None:
        return self.session.scalar(
            select(ReleaseChannelPlatform).where(
                ReleaseChannelPlatform.channel_id == channel_id,
                ReleaseChannelPlatform.platform_key == platform_key,
            )
        )

    def get_import_by_artifact(self, repository: str, artifact_id: str) -> PackageImport | None:
        return self.session.scalar(
            select(PackageImport).where(
                PackageImport.provider == "github-actions",
                PackageImport.repository == repository,
                PackageImport.artifact_id == artifact_id,
            )
        )

    def add(self, value: object) -> None:
        self.session.add(value)
