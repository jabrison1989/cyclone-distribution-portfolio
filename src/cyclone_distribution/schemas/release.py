"""Validated release API request and response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from cyclone_distribution.core.time import normalize_utc
from cyclone_distribution.models.release import (
    validate_channel_key,
    validate_platform_key,
    normalize_sha256,
    normalize_version,
)


class LatestReleaseQuery(BaseModel):
    channel: str
    platform: str
    launcher_version: str

    @field_validator("channel")
    @classmethod
    def validate_channel(cls, value: str) -> str:
        return validate_channel_key(value)

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, value: str) -> str:
        return validate_platform_key(value)

    @field_validator("launcher_version")
    @classmethod
    def validate_launcher_version(cls, value: str) -> str:
        return normalize_version(value)


class ReleasePackageResponseV1(BaseModel):
    filename: str
    sha256: str
    size_bytes: int

    @field_validator("sha256")
    @classmethod
    def normalize_hash(cls, value: str) -> str:
        return normalize_sha256(value)


class LatestReleaseResponseV1(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    schema_version: int = 1
    product_id: str
    channel: str
    version: str
    display_version: str
    build_id: str
    published_at: datetime
    minimum_launcher_version: str | None
    packages: dict[str, ReleasePackageResponseV1]

    @field_serializer("published_at")
    def serialize_published_at(self, value: datetime) -> str:
        return normalize_utc(value).isoformat().replace("+00:00", "Z")


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class DownloadGrantRequest(BaseModel):
    channel: str
    build_id: str = Field(min_length=1, max_length=128)
    platform: str
    launcher_version: str

    @field_validator("channel")
    @classmethod
    def validate_channel(cls, value: str) -> str:
        return validate_channel_key(value)

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, value: str) -> str:
        return validate_platform_key(value)

    @field_validator("launcher_version")
    @classmethod
    def validate_launcher(cls, value: str) -> str:
        return normalize_version(value)


class DownloadGrantResponse(BaseModel):
    url: str
    expires_at: datetime

    @field_serializer("expires_at")
    def serialize_expiry(self, value: datetime) -> str:
        return normalize_utc(value).isoformat().replace("+00:00", "Z")


class GitHubPublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    schema_version: int = Field(ge=1, le=1)
    workflow_run_id: int = Field(gt=0)
    workflow_name: str = Field(min_length=1, max_length=255)
    source_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    artifact_name: str = Field(min_length=1, max_length=255)
    archive_filename: str = Field(min_length=1, max_length=255)
    channel: str
    platform: str
    minimum_launcher_version: str

    @field_validator("channel")
    @classmethod
    def validate_publish_channel(cls, value: str) -> str:
        return validate_channel_key(value)

    @field_validator("platform")
    @classmethod
    def validate_publish_platform(cls, value: str) -> str:
        return validate_platform_key(value)

    @field_validator("minimum_launcher_version")
    @classmethod
    def validate_publish_launcher(cls, value: str) -> str:
        return normalize_version(value)


class GitHubPublishResponse(BaseModel):
    status: str
    product_id: str
    channel: str
    version: str
    build_id: str
    platform: str
    available_platforms: list[str]
    missing_platforms: list[str]
