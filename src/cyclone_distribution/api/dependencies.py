"""Explicit FastAPI boundary dependencies."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.orm import Session

from cyclone_distribution.db.session import get_session_factory


async def get_request_session(request: Request) -> AsyncGenerator[Session, None]:
    session = get_session_factory(request.app.state.settings)()
    try:
        yield session
    finally:
        session.close()
