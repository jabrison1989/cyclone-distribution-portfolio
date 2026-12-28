"""Environment-backed application settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from cyclone_distribution.models.release import validate_filename, validate_product_key


class Settings(BaseSettings):
    """Validated runtime configuration. Secret values are masked by Pydantic."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="CYCLONE_", extra="ignore")

    environment: str = Field(default="development", min_length=1, max_length=32)
    log_level: str = Field(default="INFO", min_length=1, max_length=16)
    log_format: str = Field(default="text", pattern="^(text|json)$")
    bind_host: str = Field(default="127.0.0.1", min_length=1, max_length=255)
    bind_port: int = Field(default=8081, ge=1, le=65535)
    public_base_url: str = "http://127.0.0.1:8081"
    database_url: str = "sqlite:///./var/data/cyclone.db"
    package_storage_path: Path = Path("./var/packages")
    temp_path: Path = Path("./var/tmp")
    download_token_ttl_seconds: int = Field(default=900, gt=0)
    github_repository: str = ""
    github_workflow_name: str = ""
    github_artifact_name: str = ""
    github_token: SecretStr | None = None
    github_allowed_workflows: str = ""
    github_legacy_product_id: str = ""
    github_metadata_filename: str = ""
    catalog_product_id: str = "package-example"
    catalog_display_name: str = "Package Example"
    publish_token: SecretStr | None = None
    download_signing_key: SecretStr | None = None
    github_artifact_max_compressed_bytes: int = Field(default=2 * 1024**3, gt=0)
    github_artifact_max_expanded_bytes: int = Field(default=4 * 1024**3, gt=0)
    github_artifact_max_entries: int = Field(default=100_000, gt=0)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        value = value.upper()
        if value not in {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}:
            raise ValueError("unsupported log level")
        return value

    @field_validator("public_base_url")
    @classmethod
    def validate_public_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("must be an HTTP(S) URL")
        return value.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        try:
            make_url(value)
        except Exception as exc:  # SQLAlchemy produces backend-specific details.
            raise ValueError("invalid database URL") from exc
        return value

    @field_validator("github_token", "publish_token", "download_signing_key", mode="before")
    @classmethod
    def normalize_empty_github_token(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("catalog_product_id")
    @classmethod
    def validate_catalog_product_id(cls, value: str) -> str:
        return validate_product_key(value)

    @field_validator("github_metadata_filename")
    @classmethod
    def validate_metadata_filename(cls, value: str) -> str:
        if not value:
            return ""
        if not value.endswith(".json"):
            raise ValueError("metadata filename must be a JSON filename")
        return validate_filename(value)

    @property
    def allowed_github_workflows(self) -> frozenset[str]:
        return frozenset(
            value.strip() for value in self.github_allowed_workflows.split(",") if value.strip()
        )

    def ensure_runtime_directories(self) -> None:
        self.package_storage_path.mkdir(parents=True, exist_ok=True)
        self.temp_path.mkdir(parents=True, exist_ok=True)
        url = make_url(self.database_url)
        if url.drivername.startswith("sqlite") and url.database and url.database != ":memory:":
            Path(url.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
