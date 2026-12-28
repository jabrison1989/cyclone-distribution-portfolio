"""FastAPI application factory and operational endpoints."""

from __future__ import annotations

import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from sqlalchemy import text

from cyclone_distribution import __version__
from cyclone_distribution.api.errors import ApiError, error_response
from cyclone_distribution.api.v1.router import router as v1_router
from cyclone_distribution.core.config import Settings, get_settings
from cyclone_distribution.core.logging import configure_logging
from cyclone_distribution.core.request_context import request_id_var
from cyclone_distribution.db.session import get_session_factory
from cyclone_distribution.schemas.release import ErrorResponse, HealthResponse
from cyclone_distribution.storage.local import LocalPackageStorage

logger = logging.getLogger("cyclone_distribution")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class RequestCorrelationMiddleware:
    """Raw ASGI middleware avoids BaseHTTPMiddleware request-body buffering."""

    def __init__(self, app: object) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, object], receive: object, send: object) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)  # type: ignore[operator]
            return
        headers = dict(scope.get("headers", []))
        candidate = headers.get(b"x-request-id", b"").decode("ascii", errors="ignore")
        request_id = candidate if _REQUEST_ID.fullmatch(candidate) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: dict[str, object]) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                message.setdefault("headers", []).append((b"x-request-id", request_id.encode()))
            await send(message)  # type: ignore[operator]

        try:
            await self.app(scope, receive, send_with_request_id)  # type: ignore[operator]
        finally:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "request method=%s path=%s status=%s elapsed_ms=%s",
                scope["method"],
                scope["path"],
                status_code,
                elapsed_ms,
            )
            request_id_var.reset(token)


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or get_settings()
    configure_logging(active_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active_settings.ensure_runtime_directories()
        LocalPackageStorage(active_settings.package_storage_path).ensure_available()
        app.state.initialized = True
        yield
        app.state.initialized = False

    app = FastAPI(title="Cyclone Distribution", version=__version__, lifespan=lifespan)
    app.state.settings = active_settings
    app.state.initialized = False
    app.add_middleware(RequestCorrelationMiddleware)

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError) -> Response:
        return error_response(exc.status_code, exc.code, exc.message, request)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> Response:
        return error_response(422, "validation_error", "Request validation failed.", request)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> Response:
        logger.exception("unhandled request failure")
        return error_response(500, "internal_error", "An unexpected service error occurred.", request)

    @app.get("/health/live", response_model=HealthResponse, responses={500: {"model": ErrorResponse}})
    @app.get("/health", response_model=HealthResponse, include_in_schema=False)
    async def live() -> HealthResponse:
        if not app.state.initialized:
            raise ApiError(500, "internal_error", "Application is not initialized.")
        return HealthResponse(version=__version__)

    @app.get("/health/ready", response_model=HealthResponse, responses={503: {"model": ErrorResponse}})
    async def ready() -> HealthResponse:
        try:
            LocalPackageStorage(active_settings.package_storage_path).ensure_available()
            if not active_settings.temp_path.is_dir():
                raise OSError("temporary storage unavailable")
            with get_session_factory(active_settings)() as session:
                session.execute(text("SELECT 1"))
        except Exception:
            logger.warning("readiness dependency check failed")
            raise ApiError(503, "service_unavailable", "Service dependencies are unavailable.") from None
        return HealthResponse(version=__version__)

    app.include_router(v1_router)
    return app


app = create_app()
