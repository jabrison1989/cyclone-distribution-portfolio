"""Signed package-download grants and delivery."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from packaging.version import Version
from sqlalchemy.orm import Session

from cyclone_distribution.api.dependencies import get_request_session
from cyclone_distribution.api.errors import ApiError
from cyclone_distribution.db.models import ReleaseChannel
from cyclone_distribution.models.release import validate_platform_key, validate_product_key
from cyclone_distribution.repositories.release_repository import ReleaseRepository
from cyclone_distribution.schemas.release import (
    DownloadGrantRequest,
    DownloadGrantResponse,
    ErrorResponse,
)
from cyclone_distribution.services.download_service import (
    issue_download_token,
    verify_download_token,
)
from cyclone_distribution.storage.local import LocalPackageStorage

router = APIRouter(tags=["downloads"])


def _key(request: Request) -> str:
    secret = request.app.state.settings.download_signing_key
    if secret is None:
        raise ApiError(503, "service_unavailable", "Package downloads are not configured.")
    return secret.get_secret_value()


@router.post(
    "/products/{product_key}/downloads",
    response_model=DownloadGrantResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def create_download_grant(
    product_key: str,
    body: DownloadGrantRequest,
    request: Request,
    session: Annotated[Session, Depends(get_request_session)],
) -> DownloadGrantResponse:
    try:
        product_key = validate_product_key(product_key)
    except ValueError as exc:
        raise ApiError(422, "validation_error", "Request validation failed.") from exc
    repo = ReleaseRepository(session)
    product = repo.get_active_product(product_key)
    if product is None:
        raise ApiError(404, "product_not_found", "Product was not found.")
    channel = repo.get_active_channel(product.id, body.channel)
    if channel is None:
        raise ApiError(404, "channel_not_found", "Release channel was not found.")
    build = repo.get_approved_build(product.id, channel.id, body.build_id)
    if build is None:
        raise ApiError(404, "release_not_found", "Release was not found.")
    if build.minimum_launcher_version and Version(body.launcher_version) < Version(
        build.minimum_launcher_version
    ):
        raise ApiError(409, "launcher_update_required", "A newer launcher version is required.")
    package = repo.get_available_package(build.id, body.platform)
    storage = LocalPackageStorage(request.app.state.settings.package_storage_path)
    if package is None or not storage.is_readable(package.storage_key):
        raise ApiError(404, "package_not_found", "Package was not found.")
    expires = int(time.time()) + request.app.state.settings.download_token_ttl_seconds
    claims = {
        "v": 1,
        "product": product_key,
        "channel": body.channel,
        "build": build.build_id,
        "platform": body.platform,
        "exp": expires,
    }
    token = issue_download_token(_key(request), claims)
    url = (
        f"{request.app.state.settings.public_base_url}/api/v1/products/{product_key}"
        f"/builds/{build.build_id}/packages/{body.platform}/download?token={token}"
    )
    return DownloadGrantResponse(url=url, expires_at=datetime.fromtimestamp(expires, tz=UTC))


@router.get("/products/{product_key}/builds/{build_id}/packages/{platform}/download")
async def download_package(
    product_key: str,
    build_id: str,
    platform: str,
    token: str,
    request: Request,
    session: Annotated[Session, Depends(get_request_session)],
) -> FileResponse:
    try:
        product_key = validate_product_key(product_key)
        platform = validate_platform_key(platform)
        claims = verify_download_token(_key(request), token)
    except ValueError as exc:
        raise ApiError(
            403, "invalid_download_token", "The download token is invalid or expired."
        ) from exc
    if (claims.get("product"), claims.get("build"), claims.get("platform")) != (
        product_key,
        build_id,
        platform,
    ):
        raise ApiError(403, "invalid_download_token", "The download token has the wrong scope.")
    repo = ReleaseRepository(session)
    product = repo.get_active_product(product_key)
    build = None if product is None else repo.get_build_any(product.id, build_id)
    package = None if build is None else repo.get_available_package(build.id, platform)
    channel = None if build is None else session.get(ReleaseChannel, build.channel_id)
    if (
        build is None
        or not build.is_approved
        or package is None
        or channel is None
        or channel.channel_key != claims.get("channel")
    ):
        raise ApiError(404, "package_not_found", "Package was not found.")
    path = LocalPackageStorage(request.app.state.settings.package_storage_path).resolve(
        package.storage_key
    )
    if not path.is_file():
        raise ApiError(404, "package_not_found", "Package was not found.")
    return FileResponse(
        path,
        filename=package.filename,
        media_type=package.content_type,
        headers={"ETag": f'"{package.sha256}"'},
    )
