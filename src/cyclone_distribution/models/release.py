"""Canonical release values and validation functions."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from packaging.version import InvalidVersion, Version

CHANNEL_KEYS = frozenset({"demo", "stable"})
PLATFORM_KEYS = frozenset({"linux-x86_64", "windows-x86_64"})
_PRODUCT_KEY = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")


def validate_product_key(value: str) -> str:
    if not _PRODUCT_KEY.fullmatch(value):
        raise ValueError("product key must be a lowercase URL-safe identifier")
    return value


def validate_channel_key(value: str) -> str:
    if value not in CHANNEL_KEYS:
        raise ValueError("unsupported release channel")
    return value


def validate_platform_key(value: str) -> str:
    if value not in PLATFORM_KEYS:
        raise ValueError("unsupported platform")
    return value


def normalize_version(value: str) -> str:
    try:
        return str(Version(value))
    except InvalidVersion as exc:
        raise ValueError("invalid version") from exc


def validate_display_value(value: str, field_name: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{field_name} must not be empty")
    return value


def validate_build_id(value: str) -> str:
    value = value.strip()
    if not value or len(value) > 128:
        raise ValueError("build ID must be non-empty and at most 128 characters")
    return value


def validate_filename(value: str) -> str:
    if not value or len(value) > 255 or value != PurePosixPath(value).name or "/" in value or "\\" in value:
        raise ValueError("filename must be a plain filename")
    return value


def validate_storage_key(value: str) -> str:
    path = PurePosixPath(value)
    if not value or path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("storage key must be a relative non-traversing path")
    if "\\" in value:
        raise ValueError("storage key must use forward slashes")
    return path.as_posix()


def normalize_sha256(value: str) -> str:
    if not _SHA256.fullmatch(value):
        raise ValueError("sha256 must be exactly 64 hexadecimal characters")
    return value.lower()
