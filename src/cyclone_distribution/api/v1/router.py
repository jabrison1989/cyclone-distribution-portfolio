"""Versioned API router."""

from fastapi import APIRouter

from cyclone_distribution.api.v1.releases import router as releases_router
from cyclone_distribution.api.v1.downloads import router as downloads_router
from cyclone_distribution.api.v1.publishing import router as publishing_router

router = APIRouter(prefix="/api/v1")
router.include_router(releases_router)
router.include_router(downloads_router)
router.include_router(publishing_router)
