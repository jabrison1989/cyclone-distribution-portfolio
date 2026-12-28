"""Public error mapping helpers."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from cyclone_distribution.core.request_context import request_id_var


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message


def error_response(status_code: int, code: str, message: str, request: Request | None = None) -> JSONResponse:
    request_id = request_id_var.get()
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "request_id": request_id}},
        headers={"X-Request-ID": request_id},
    )
