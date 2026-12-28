"""Authenticated GitHub Actions artifact import workflow."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from cyclone_distribution.core.config import Settings
from cyclone_distribution.db.models import Build, Package, PackageImport
from cyclone_distribution.models.release import normalize_version, validate_build_id, validate_filename
from cyclone_distribution.repositories.release_repository import ReleaseRepository
from cyclone_distribution.schemas.release import GitHubPublishRequest, GitHubPublishResponse
from cyclone_distribution.storage.local import LocalPackageStorage


class ImportFailure(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status, self.code, self.message = status, code, message


class BuildMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: int = Field(ge=1, le=2)
    product_id: str | None = None
    version: str
    display_version: str
    channel: str
    build_id: str
    platform: str


@dataclass(frozen=True)
class ExtractedDistribution:
    metadata: BuildMetadata
    sha256: str
    size_bytes: int
    content_type: str


def _safe_member_name(name: str, *, directory: bool = False) -> str:
    candidate = name.rstrip("/") if directory else name
    path = PurePosixPath(candidate)
    if (
        not candidate
        or "\\" in name
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in path.parts)
    ):
        raise ImportFailure(422, "invalid_artifact", "The artifact contains an unsafe entry.")
    return path.as_posix().casefold()


def _metadata_from_zip(
    archive: Path, settings: Settings, metadata_filename: str
) -> BuildMetadata:
    try:
        with zipfile.ZipFile(archive) as bundle:
            infos = bundle.infolist()
            if len(infos) > settings.github_artifact_max_entries:
                raise ImportFailure(422, "invalid_artifact", "The artifact has too many entries.")
            expanded = 0
            seen: set[str] = set()
            metadata_entries: list[zipfile.ZipInfo] = []
            for info in infos:
                name = info.filename
                mode = info.external_attr >> 16
                file_type = stat.S_IFMT(mode)
                is_directory = info.is_dir()
                normalized = _safe_member_name(name, directory=is_directory)
                if normalized in seen or info.flag_bits & 1 or file_type not in {
                    0,
                    stat.S_IFREG,
                    stat.S_IFDIR,
                }:
                    raise ImportFailure(
                        422, "invalid_artifact", "The artifact contains an unsafe entry."
                    )
                seen.add(normalized)
                expanded += info.file_size
                if expanded > settings.github_artifact_max_expanded_bytes:
                    raise ImportFailure(
                        422, "invalid_artifact", "The artifact expands beyond the configured limit."
                    )
                if not is_directory and PurePosixPath(name).name == metadata_filename:
                    metadata_entries.append(info)
            if len(metadata_entries) != 1:
                raise ImportFailure(
                    422,
                    "invalid_artifact",
                    "The artifact must contain exactly one build metadata file.",
                )
            raw = bundle.read(metadata_entries[0])
            if len(raw) > 64 * 1024 or raw.lstrip().lower().startswith((b"<html", b"<!doctype")):
                raise ImportFailure(422, "invalid_artifact", "Build metadata is invalid.")
            return BuildMetadata.model_validate_json(raw)
    except ImportFailure:
        raise
    except (zipfile.BadZipFile, KeyError, ValidationError, ValueError) as exc:
        raise ImportFailure(
            422, "invalid_artifact", "The distribution archive is not a valid Cyclone package."
        ) from exc


def _metadata_from_tar_gz(
    archive: Path, settings: Settings, metadata_filename: str
) -> BuildMetadata:
    try:
        with tarfile.open(archive, mode="r:gz") as bundle:
            expanded = 0
            entry_count = 0
            seen: set[str] = set()
            metadata_entries: list[tarfile.TarInfo] = []
            for info in bundle:
                entry_count += 1
                if entry_count > settings.github_artifact_max_entries:
                    raise ImportFailure(422, "invalid_artifact", "The artifact has too many entries.")
                normalized = _safe_member_name(info.name, directory=info.isdir())
                if normalized in seen or not (info.isfile() or info.isdir()):
                    raise ImportFailure(
                        422, "invalid_artifact", "The artifact contains an unsafe entry."
                    )
                seen.add(normalized)
                expanded += info.size
                if expanded > settings.github_artifact_max_expanded_bytes:
                    raise ImportFailure(
                        422, "invalid_artifact", "The artifact expands beyond the configured limit."
                    )
                if info.isfile() and PurePosixPath(info.name).name == metadata_filename:
                    metadata_entries.append(info)
            if len(metadata_entries) != 1:
                raise ImportFailure(
                    422,
                    "invalid_artifact",
                    "The artifact must contain exactly one build metadata file.",
                )
            extracted = bundle.extractfile(metadata_entries[0])
            if extracted is None:
                raise ImportFailure(422, "invalid_artifact", "Build metadata is invalid.")
            raw = extracted.read(64 * 1024 + 1)
            if len(raw) > 64 * 1024 or raw.lstrip().lower().startswith((b"<html", b"<!doctype")):
                raise ImportFailure(422, "invalid_artifact", "Build metadata is invalid.")
            return BuildMetadata.model_validate_json(raw)
    except ImportFailure:
        raise
    except (tarfile.TarError, ValidationError, ValueError, OSError) as exc:
        raise ImportFailure(
            422, "invalid_artifact", "The distribution archive is not a valid Cyclone package."
        ) from exc


def _extract_distribution(
    artifact: Path,
    archive_filename: str,
    destination: Path,
    settings: Settings,
    *,
    product_key: str = "package-example",
) -> ExtractedDistribution:
    try:
        archive_filename = validate_filename(archive_filename)
    except ValueError as exc:
        raise ImportFailure(422, "invalid_artifact", "Archive filename is invalid.") from exc
    if archive_filename.endswith(".tar.gz"):
        content_type = "application/gzip"
        metadata_reader = _metadata_from_tar_gz
    elif archive_filename.endswith(".zip"):
        content_type = "application/zip"
        metadata_reader = _metadata_from_zip
    else:
        raise ImportFailure(
            422, "invalid_artifact", "The requested distribution archive type is unsupported."
        )

    try:
        with zipfile.ZipFile(artifact) as bundle:
            infos = bundle.infolist()
            if len(infos) > settings.github_artifact_max_entries:
                raise ImportFailure(422, "invalid_artifact", "The artifact has too many entries.")
            seen: set[str] = set()
            matching: list[zipfile.ZipInfo] = []
            unexpected_files: list[zipfile.ZipInfo] = []
            for info in infos:
                mode = info.external_attr >> 16
                file_type = stat.S_IFMT(mode)
                normalized = _safe_member_name(info.filename, directory=info.is_dir())
                if normalized in seen or info.flag_bits & 1 or file_type not in {
                    0,
                    stat.S_IFREG,
                    stat.S_IFDIR,
                }:
                    raise ImportFailure(
                        422, "invalid_artifact", "The artifact contains an unsafe entry."
                    )
                seen.add(normalized)
                if info.is_dir():
                    continue
                if info.filename == archive_filename:
                    matching.append(info)
                else:
                    unexpected_files.append(info)
            if len(matching) != 1:
                raise ImportFailure(
                    422,
                    "invalid_artifact",
                    "The artifact must contain exactly one requested distribution archive.",
                )
            if unexpected_files:
                raise ImportFailure(
                    422, "invalid_artifact", "The artifact contains unexpected files."
                )

            digest = hashlib.sha256()
            size_bytes = 0
            with bundle.open(matching[0]) as source, destination.open("wb") as output:
                while chunk := source.read(1024 * 1024):
                    size_bytes += len(chunk)
                    if size_bytes > settings.github_artifact_max_expanded_bytes:
                        raise ImportFailure(
                            422,
                            "invalid_artifact",
                            "The distribution archive exceeds the configured size limit.",
                        )
                    digest.update(chunk)
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())
            if size_bytes == 0:
                raise ImportFailure(422, "invalid_artifact", "The distribution archive is empty.")
    except ImportFailure:
        destination.unlink(missing_ok=True)
        raise
    except (zipfile.BadZipFile, KeyError, OSError) as exc:
        destination.unlink(missing_ok=True)
        raise ImportFailure(
            422, "invalid_artifact", "The GitHub artifact is not a valid wrapper ZIP."
        ) from exc

    try:
        metadata_filename = settings.github_metadata_filename or f"{product_key}-build.json"
        metadata = metadata_reader(destination, settings, metadata_filename)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return ExtractedDistribution(
        metadata=metadata,
        sha256=digest.hexdigest(),
        size_bytes=size_bytes,
        content_type=content_type,
    )


async def _github_json(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
    try:
        response = await client.get(url)
        response.raise_for_status()
        value = response.json()
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (httpx.HTTPError, ValueError) as exc:
        raise ImportFailure(
            502, "github_unavailable", "GitHub artifact verification failed."
        ) from exc


async def import_github_artifact(
    session: Session,
    settings: Settings,
    product_key: str,
    request: GitHubPublishRequest,
) -> tuple[GitHubPublishResponse, bool]:
    if not settings.github_repository or settings.github_token is None:
        raise ImportFailure(503, "publisher_unavailable", "GitHub publishing is not configured.")
    if request.workflow_name not in settings.allowed_github_workflows:
        raise ImportFailure(403, "workflow_not_allowed", "The workflow is not allowed to publish.")
    try:
        validate_filename(request.archive_filename)
    except ValueError as exc:
        raise ImportFailure(422, "invalid_artifact", "Archive filename is invalid.") from exc
    repo = ReleaseRepository(session)
    product = repo.get_active_product(product_key)
    if product is None:
        raise ImportFailure(404, "product_not_found", "Product was not found.")
    channel = repo.get_active_channel(product.id, request.channel)
    if channel is None:
        raise ImportFailure(404, "channel_not_found", "Release channel was not found.")
    required = set(repo.get_required_platforms(channel.id))
    if request.platform not in required:
        raise ImportFailure(
            422, "platform_not_required", "The platform is not configured for this channel."
        )

    headers = {
        "Authorization": f"Bearer {settings.github_token.get_secret_value()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    base = f"https://api.github.com/repos/{settings.github_repository}/actions"
    async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=120) as client:
        run = await _github_json(client, f"{base}/runs/{request.workflow_run_id}")
        if (
            run.get("status") != "completed"
            or run.get("conclusion") != "success"
            or run.get("head_sha") != request.source_revision
            or request.workflow_name not in {run.get("name"), run.get("path")}
        ):
            raise ImportFailure(
                409, "workflow_mismatch", "The workflow run is not a matching successful build."
            )
        listing = await _github_json(
            client, f"{base}/runs/{request.workflow_run_id}/artifacts?per_page=100"
        )
        matches = [
            item
            for item in listing.get("artifacts", [])
            if isinstance(item, dict)
            and item.get("name") == request.artifact_name
            and not item.get("expired")
        ]
        if len(matches) != 1:
            raise ImportFailure(
                409, "artifact_mismatch", "Exactly one matching non-expired artifact is required."
            )
        artifact = matches[0]
        artifact_id = str(artifact.get("id", ""))
        existing = repo.get_import_by_artifact(settings.github_repository, artifact_id)
        if existing is not None:
            package = session.get(Package, existing.package_id)
            build = None if package is None else session.get(Build, package.build_id)
            if (
                package is None
                or build is None
                or package.platform_key != request.platform
                or package.filename != request.archive_filename
            ):
                raise ImportFailure(
                    409, "artifact_conflict", "The artifact was already imported differently."
                )
            available = sorted(
                platform for platform in required if repo.get_available_package(build.id, platform)
            )
            return GitHubPublishResponse(
                status="published" if build.is_approved else "pending",
                product_id=product_key,
                channel=request.channel,
                version=build.version,
                build_id=build.build_id,
                platform=package.platform_key,
                available_platforms=available,
                missing_platforms=sorted(required - set(available)),
            ), False

        temporary_fd, temporary_name = tempfile.mkstemp(
            prefix="github-artifact-", suffix=".zip", dir=settings.temp_path
        )
        os.close(temporary_fd)
        temporary = Path(temporary_name)
        distribution_fd, distribution_name = tempfile.mkstemp(
            prefix="github-distribution-", dir=settings.temp_path
        )
        os.close(distribution_fd)
        distribution = Path(distribution_name)
        try:
            try:
                async with client.stream("GET", str(artifact["archive_download_url"])) as response:
                    response.raise_for_status()
                    total = 0
                    with temporary.open("wb") as output:
                        async for chunk in response.aiter_bytes():
                            total += len(chunk)
                            if total > settings.github_artifact_max_compressed_bytes:
                                raise ImportFailure(
                                    422,
                                    "invalid_artifact",
                                    "The artifact exceeds the configured size limit.",
                                )
                            output.write(chunk)
                if total == 0:
                    raise ImportFailure(422, "invalid_artifact", "The artifact is empty.")
            except ImportFailure:
                raise
            except (httpx.HTTPError, KeyError) as exc:
                raise ImportFailure(
                    502, "github_unavailable", "GitHub artifact download failed."
                ) from exc
            extracted = _extract_distribution(
                temporary, request.archive_filename, distribution, settings, product_key=product_key
            )
            metadata = extracted.metadata
            metadata_product = metadata.product_id
            if metadata.schema_version == 1:
                if settings.github_legacy_product_id != product_key:
                    raise ImportFailure(
                        422,
                        "invalid_artifact",
                        "Legacy artifact product mapping is not configured.",
                    )
                metadata_product = product_key
            if (
                metadata_product != product_key
                or metadata.channel != request.channel
                or metadata.platform != request.platform
                or metadata.build_id != request.source_revision
            ):
                raise ImportFailure(
                    409,
                    "metadata_mismatch",
                    "Artifact metadata does not match the workflow notification.",
                )
            version = normalize_version(metadata.version)
            build_id = validate_build_id(metadata.build_id)
            build = repo.get_build_any(product.id, build_id)
            if build is None:
                build = Build(
                    product_id=product.id,
                    channel_id=channel.id,
                    version=version,
                    display_version=metadata.display_version,
                    build_id=build_id,
                    minimum_launcher_version=request.minimum_launcher_version,
                    published_at=datetime.fromisoformat(
                        str(run["updated_at"]).replace("Z", "+00:00")
                    ).astimezone(UTC),
                    is_approved=False,
                    is_active=True,
                )
                repo.add(build)
                session.flush()
            elif (
                build.channel_id != channel.id
                or build.version != version
                or build.display_version != metadata.display_version
                or build.minimum_launcher_version != request.minimum_launcher_version
            ):
                raise ImportFailure(
                    409, "build_conflict", "The build already exists with different metadata."
                )
            if repo.get_package_any(build.id, request.platform) is not None:
                raise ImportFailure(
                    409, "package_conflict", "The build platform was already imported differently."
                )
            storage_key = f"{product_key}/{request.channel}/{build_id}/{request.archive_filename}"
            destination = LocalPackageStorage(settings.package_storage_path).resolve(storage_key)
            destination.parent.mkdir(parents=True, exist_ok=True)
            staged = destination.with_name(f".{destination.name}.part-{os.getpid()}")
            try:
                with distribution.open("rb") as source, staged.open("wb") as target:
                    shutil.copyfileobj(source, target)
                    target.flush()
                    os.fsync(target.fileno())
                os.replace(staged, destination)
            finally:
                staged.unlink(missing_ok=True)
            package = Package(
                build_id=build.id,
                platform_key=request.platform,
                filename=request.archive_filename,
                storage_key=storage_key,
                sha256=extracted.sha256,
                size_bytes=extracted.size_bytes,
                content_type=extracted.content_type,
                is_available=True,
            )
            repo.add(package)
            session.flush()
            repo.add(
                PackageImport(
                    package_id=package.id,
                    provider="github-actions",
                    repository=settings.github_repository,
                    workflow_run_id=str(request.workflow_run_id),
                    workflow_name=request.workflow_name,
                    artifact_id=artifact_id,
                    artifact_name=request.artifact_name,
                    source_revision=request.source_revision,
                )
            )
            session.flush()
            available = sorted(
                platform for platform in required if repo.get_available_package(build.id, platform)
            )
            build.is_approved = set(available) == required
            response = GitHubPublishResponse(
                status="published" if build.is_approved else "pending",
                product_id=product_key,
                channel=request.channel,
                version=build.version,
                build_id=build.build_id,
                platform=request.platform,
                available_platforms=available,
                missing_platforms=sorted(required - set(available)),
            )
            return response, True
        finally:
            temporary.unlink(missing_ok=True)
            distribution.unlink(missing_ok=True)
