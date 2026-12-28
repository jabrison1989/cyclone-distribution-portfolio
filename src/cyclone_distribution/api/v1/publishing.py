"""Protected release publishing endpoints."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.orm import Session

from cyclone_distribution.api.dependencies import get_request_session
from cyclone_distribution.api.errors import ApiError
from cyclone_distribution.models.release import validate_product_key
from cyclone_distribution.schemas.release import GitHubPublishRequest, GitHubPublishResponse
from cyclone_distribution.services.github_import_service import (
    ImportFailure,
    import_github_artifact,
)

router = APIRouter(tags=["publishing"])


@router.post(
    "/products/{product_key}/releases/publish/github-actions",
    response_model=GitHubPublishResponse,
)
async def publish_github_actions(
    product_key: str,
    body: GitHubPublishRequest,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_request_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> GitHubPublishResponse:
    configured = request.app.state.settings.publish_token
    supplied = authorization.removeprefix("Bearer ") if authorization else ""
    if configured is None or not hmac.compare_digest(supplied, configured.get_secret_value()):
        raise ApiError(401, "unauthorized", "Publisher authorization failed.")
    try:
        product_key = validate_product_key(product_key)
        with session.begin():
            result, created = await import_github_artifact(
                session, request.app.state.settings, product_key, body
            )
    except ValueError as exc:
        raise ApiError(422, "validation_error", "Request validation failed.") from exc
    except ImportFailure as exc:
        raise ApiError(exc.status, exc.code, exc.message) from exc
    response.status_code = 201 if created else 200
    return result
