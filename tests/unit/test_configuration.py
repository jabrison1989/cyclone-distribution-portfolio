from __future__ import annotations

import pytest
from pydantic import SecretStr, ValidationError

from cyclone_distribution.core.config import Settings


def test_sqlite_defaults_and_masked_secret(tmp_path) -> None:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'local.db'}",
        package_storage_path=tmp_path / "packages",
        temp_path=tmp_path / "temp",
        github_token=SecretStr("do-not-log-this"),
    )
    assert settings.database_url.startswith("sqlite:///")
    assert "do-not-log-this" not in repr(settings)
    assert settings.github_token is not None


def test_github_token_is_optional() -> None:
    assert Settings(_env_file=None).github_token is None


@pytest.mark.parametrize("value", ["../build.json", "subdir/build.json", "build.txt"])
def test_rejects_unsafe_or_non_json_metadata_filename(value: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, github_metadata_filename=value)
