from __future__ import annotations

from datetime import UTC, datetime

import pytest

from cyclone_distribution.core.time import normalize_utc
from cyclone_distribution.models.release import (
    normalize_sha256,
    normalize_version,
    validate_channel_key,
    validate_filename,
    validate_platform_key,
    validate_product_key,
    validate_storage_key,
)
from cyclone_distribution.storage.local import LocalPackageStorage


@pytest.mark.parametrize("value", ["package-example", "product-2"])
def test_valid_product_keys(value: str) -> None:
    assert validate_product_key(value) == value


@pytest.mark.parametrize("value", ["Package-Example", "bad_key", "../bad"])
def test_invalid_product_keys(value: str) -> None:
    with pytest.raises(ValueError):
        validate_product_key(value)


def test_canonical_channel_platform_version_and_hash() -> None:
    assert validate_channel_key("demo") == "demo"
    assert validate_platform_key("linux-x86_64") == "linux-x86_64"
    assert normalize_version("v1.0") == "1.0"
    assert normalize_sha256("A" * 64) == "a" * 64
    with pytest.raises(ValueError):
        validate_channel_key("nightly")
    with pytest.raises(ValueError):
        validate_platform_key("macos-arm64")
    with pytest.raises(ValueError):
        normalize_version("not-a-version")


def test_filename_and_storage_traversal_rejected(tmp_path) -> None:
    with pytest.raises(ValueError):
        validate_filename("../archive.zip")
    with pytest.raises(ValueError):
        validate_storage_key("../archive.zip")
    storage = LocalPackageStorage(tmp_path)
    assert storage.resolve("product/archive.zip") == tmp_path.resolve() / "product/archive.zip"
    with pytest.raises(ValueError):
        storage.resolve("../../etc/passwd")


def test_timezone_policy_rejects_naive_and_normalizes_aware() -> None:
    with pytest.raises(ValueError):
        normalize_utc(datetime(2026, 1, 1))
    assert normalize_utc(datetime(2026, 1, 1, tzinfo=UTC)).tzinfo is UTC
