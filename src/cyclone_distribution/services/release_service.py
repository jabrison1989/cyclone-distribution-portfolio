"""Release selection rules independent of HTTP."""

from __future__ import annotations

from cyclone_distribution.db.models import Build, Package, Product
from cyclone_distribution.repositories.release_repository import ReleaseRepository
from cyclone_distribution.services.errors import (
    ChannelNotFound,
    PackageNotFound,
    ProductNotFound,
    ReleaseNotFound,
)


class ReleaseService:
    def __init__(self, repository: ReleaseRepository) -> None:
        self.repository = repository

    def latest_release(
        self, product_key: str, channel_key: str, platform_key: str, launcher_version: str
    ) -> tuple[Product, Build, Package]:
        product = self.repository.get_active_product(product_key)
        if product is None:
            raise ProductNotFound()
        channel = self.repository.get_active_channel(product.id, channel_key)
        if channel is None:
            raise ChannelNotFound()
        build = self.repository.get_latest_approved_build(product.id, channel.id)
        if build is None:
            raise ReleaseNotFound()
        # Release discovery returns the server-owned minimum for the launcher to present.
        # A future download-authorization endpoint will enforce the minimum server-side.
        package = self.repository.get_available_package(build.id, platform_key)
        if package is None:
            raise PackageNotFound()
        return product, build, package
