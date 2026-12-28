"""Read-only release-discovery endpoint."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from cyclone_distribution.api.dependencies import get_request_session
from cyclone_distribution.api.errors import ApiError
from cyclone_distribution.models.release import validate_product_key
from cyclone_distribution.repositories.release_repository import ReleaseRepository
from cyclone_distribution.schemas.release import (
    ErrorResponse,
    LatestReleaseQuery,
    LatestReleaseResponseV1,
)
from cyclone_distribution.services.errors import (
    ChannelNotFound,
    PackageNotFound,
    ProductNotFound,
    ReleaseNotFound,
)
from cyclone_distribution.services.release_service import ReleaseService

router = APIRouter(tags=["releases"])

_ERROR_STATUSES = {
    ProductNotFound: 404,
    ChannelNotFound: 404,
    ReleaseNotFound: 404,
    PackageNotFound: 404,
}


@router.get(
    "/products/{product_key}/releases/latest",
    response_model=LatestReleaseResponseV1,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def get_latest_release(
    product_key: str,
    request: Request,
    session: Annotated[Session, Depends(get_request_session)],
) -> LatestReleaseResponseV1:
    try:
        product_key = validate_product_key(product_key)
        query = LatestReleaseQuery.model_validate(dict(request.query_params))
    except (ValueError, ValidationError) as exc:
        raise ApiError(422, "validation_error", "Request validation failed.") from exc
    try:
        product, build, package = ReleaseService(ReleaseRepository(session)).latest_release(
            product_key, query.channel, query.platform, query.launcher_version
        )
        response = LatestReleaseResponseV1(
            product_id=product.product_key,
            channel=query.channel,
            version=build.version,
            display_version=build.display_version,
            build_id=build.build_id,
            published_at=build.published_at,
            minimum_launcher_version=build.minimum_launcher_version,
            packages={
                package.platform_key: {
                    "filename": package.filename,
                    "sha256": package.sha256,
                    "size_bytes": package.size_bytes,
                }
            },
        )
    except tuple(_ERROR_STATUSES) as exc:
        raise ApiError(_ERROR_STATUSES[type(exc)], exc.code, exc.message) from exc
    return response
