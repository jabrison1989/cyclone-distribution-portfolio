from __future__ import annotations

import asyncio
import hashlib
import io
import json
from pathlib import Path
import stat
import tarfile
from collections.abc import Callable
import zipfile

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from cyclone_distribution.core.config import Settings
from cyclone_distribution.db.models import Package
from cyclone_distribution.db.session import get_session_factory
from cyclone_distribution.schemas.release import GitHubPublishRequest
from cyclone_distribution.services import github_import_service
from cyclone_distribution.services.github_import_service import (
    ImportFailure,
    _extract_distribution,
)
from cyclone_distribution.services.seed_service import seed_catalog


def _metadata(platform: str) -> bytes:
    return json.dumps(
        {
            "schema_version": 2,
            "product_id": "package-example",
            "version": "0.1.9",
            "display_version": "v0.1.9-demo",
            "channel": "demo",
            "build_id": "a" * 40,
            "platform": platform,
        }
    ).encode()


def _linux_distribution(path: Path, metadata_filename: str = "package-example-build.json") -> bytes:
    with tarfile.open(path, "w:gz") as bundle:
        for name, content in (
            (f"package-example/{metadata_filename}", _metadata("linux-x86_64")),
            ("package-example/package-example/package-example", b"linux-example"),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(content)
            bundle.addfile(info, io.BytesIO(content))
    return path.read_bytes()


def _windows_distribution(path: Path, metadata_filename: str = "package-example-build.json") -> bytes:
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(f"package-example/{metadata_filename}", _metadata("windows-x86_64"))
        bundle.writestr("package-example/package-example/package-example.exe", b"windows-example")
    return path.read_bytes()


@pytest.mark.parametrize(
    ("platform", "filename", "builder", "content_type"),
    [
        ("linux-x86_64", "package-example-linux.tar.gz", _linux_distribution, "application/gzip"),
        ("windows-x86_64", "package-example-windows.zip", _windows_distribution, "application/zip"),
    ],
)
def test_extracts_one_requested_distribution_and_hashes_inner_archive(
    tmp_path: Path,
    platform: str,
    filename: str,
    builder: Callable[[Path], bytes],
    content_type: str,
) -> None:
    inner = builder(tmp_path / filename)
    wrapper = tmp_path / "github-artifact.zip"
    with zipfile.ZipFile(wrapper, "w") as bundle:
        bundle.writestr(filename, inner)

    destination = tmp_path / "extracted"
    result = _extract_distribution(wrapper, filename, destination, Settings(_env_file=None))

    assert destination.read_bytes() == inner
    assert result.metadata.platform == platform
    assert result.metadata.product_id == "package-example"
    assert result.sha256 == hashlib.sha256(inner).hexdigest()
    assert result.size_bytes == len(inner)
    assert result.content_type == content_type
    assert result.sha256 != hashlib.sha256(wrapper.read_bytes()).hexdigest()


def test_rejects_missing_expected_inner_archive(tmp_path: Path) -> None:
    wrapper = tmp_path / "artifact.zip"
    with zipfile.ZipFile(wrapper, "w") as bundle:
        bundle.writestr("different.tar.gz", b"not requested")

    with pytest.raises(ImportFailure, match="exactly one requested"):
        _extract_distribution(
            wrapper, "package-example-linux.tar.gz", tmp_path / "output", Settings(_env_file=None)
        )


def test_rejects_duplicate_matching_archives(tmp_path: Path) -> None:
    filename = "package-example-windows.zip"
    inner = _windows_distribution(tmp_path / filename)
    wrapper = tmp_path / "artifact.zip"
    with pytest.warns(UserWarning, match="Duplicate name"):
        with zipfile.ZipFile(wrapper, "w") as bundle:
            bundle.writestr(filename, inner)
            bundle.writestr(filename, inner)

    with pytest.raises(ImportFailure, match="unsafe entry"):
        _extract_distribution(wrapper, filename, tmp_path / "output", Settings(_env_file=None))


def test_rejects_unexpected_extra_files(tmp_path: Path) -> None:
    filename = "package-example-linux.tar.gz"
    inner = _linux_distribution(tmp_path / filename)
    wrapper = tmp_path / "artifact.zip"
    with zipfile.ZipFile(wrapper, "w") as bundle:
        bundle.writestr(filename, inner)
        bundle.writestr("notes.txt", b"unexpected")

    with pytest.raises(ImportFailure, match="unexpected files"):
        _extract_distribution(wrapper, filename, tmp_path / "output", Settings(_env_file=None))


@pytest.mark.parametrize("unsafe_name", ["../package-example-linux.tar.gz", "/absolute.tar.gz"])
def test_rejects_traversal_and_absolute_wrapper_entries(
    tmp_path: Path, unsafe_name: str
) -> None:
    wrapper = tmp_path / "artifact.zip"
    with zipfile.ZipFile(wrapper, "w") as bundle:
        bundle.writestr(unsafe_name, b"unsafe")

    with pytest.raises(ImportFailure, match="unsafe entry"):
        _extract_distribution(
            wrapper, "package-example-linux.tar.gz", tmp_path / "output", Settings(_env_file=None)
        )


def test_rejects_wrapper_symlink_entry(tmp_path: Path) -> None:
    filename = "package-example-linux.tar.gz"
    wrapper = tmp_path / "artifact.zip"
    symlink = zipfile.ZipInfo(filename)
    symlink.create_system = 3
    symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(wrapper, "w") as bundle:
        bundle.writestr(symlink, "target")

    with pytest.raises(ImportFailure, match="unsafe entry"):
        _extract_distribution(wrapper, filename, tmp_path / "output", Settings(_env_file=None))


def test_rejects_unsafe_entries_inside_distribution(tmp_path: Path) -> None:
    filename = "package-example-windows.zip"
    inner_path = tmp_path / filename
    symlink = zipfile.ZipInfo("package-example/link")
    symlink.create_system = 3
    symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(inner_path, "w") as inner:
        inner.writestr("package-example/package-example-build.json", _metadata("windows-x86_64"))
        inner.writestr("../escape", b"unsafe")
        inner.writestr(symlink, "target")
    wrapper = tmp_path / "artifact.zip"
    with zipfile.ZipFile(wrapper, "w") as bundle:
        bundle.write(inner_path, filename)

    with pytest.raises(ImportFailure, match="unsafe entry"):
        _extract_distribution(wrapper, filename, tmp_path / "output", Settings(_env_file=None))
    assert not (tmp_path / "output").exists()


def test_importer_persists_inner_archive_and_its_digest(
    migrated_settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    filename = "package-example-linux.tar.gz"
    artifact_name = "package-example-linux"
    inner = _linux_distribution(tmp_path / filename)
    wrapper_buffer = io.BytesIO()
    with zipfile.ZipFile(wrapper_buffer, "w") as wrapper:
        wrapper.writestr(filename, inner)
    wrapper_bytes = wrapper_buffer.getvalue()
    revision = "a" * 40

    migrated_settings.ensure_runtime_directories()
    migrated_settings.github_repository = "owner/example"
    migrated_settings.github_token = SecretStr("test-github-token")
    migrated_settings.github_allowed_workflows = "Build Linux Demo"

    async def fake_github_json(client: object, url: str) -> dict[str, object]:
        del client
        if url.endswith("/runs/123"):
            return {
                "status": "completed",
                "conclusion": "success",
                "head_sha": revision,
                "name": "Build Linux Demo",
                "path": ".github/workflows/linux-demo-build.yml",
                "updated_at": "2026-07-19T12:00:00Z",
            }
        return {
            "artifacts": [
                {
                    "id": 456,
                    "name": artifact_name,
                    "expired": False,
                    "archive_download_url": "https://api.github.test/artifact.zip",
                }
            ]
        }

    class FakeStream:
        def __init__(self, response: httpx.Response) -> None:
            self.response = response

        async def __aenter__(self) -> httpx.Response:
            return self.response

        async def __aexit__(self, *args: object) -> None:
            return None

    class FakeAsyncClient:
        async def __aenter__(self) -> FakeAsyncClient:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        def stream(self, method: str, url: str) -> FakeStream:
            assert method == "GET"
            assert url == "https://api.github.test/artifact.zip"
            return FakeStream(
                httpx.Response(
                    200,
                    content=wrapper_bytes,
                    request=httpx.Request(method, url),
                )
            )

    monkeypatch.setattr(github_import_service, "_github_json", fake_github_json)
    monkeypatch.setattr(
        github_import_service.httpx,
        "AsyncClient",
        lambda **kwargs: FakeAsyncClient(),
    )

    body = GitHubPublishRequest(
        schema_version=1,
        workflow_run_id=123,
        workflow_name="Build Linux Demo",
        source_revision=revision,
        artifact_name=artifact_name,
        archive_filename=filename,
        channel="demo",
        platform="linux-x86_64",
        minimum_launcher_version="0.1.0",
    )
    with get_session_factory(migrated_settings)() as session, session.begin():
        seed_catalog(session)
        result, created = asyncio.run(
            github_import_service.import_github_artifact(
                session, migrated_settings, "package-example", body
            )
        )
        package = session.scalar(select(Package))

    assert created is True
    assert result.status == "pending"
    assert package is not None
    assert package.filename == filename
    assert package.content_type == "application/gzip"
    assert package.sha256 == hashlib.sha256(inner).hexdigest()
    assert package.size_bytes == len(inner)
    assert (migrated_settings.package_storage_path / package.storage_key).read_bytes() == inner
    assert (migrated_settings.package_storage_path / package.storage_key).read_bytes() != wrapper_bytes


@pytest.mark.parametrize(("filename", "builder"), [
    ("example-linux.tar.gz", _linux_distribution),
    ("example-windows.zip", _windows_distribution),
])
def test_extracts_custom_metadata_filename(tmp_path: Path, filename: str, builder) -> None:
    inner = builder(tmp_path / filename, "custom-build.json")
    wrapper = tmp_path / "github-artifact.zip"
    with zipfile.ZipFile(wrapper, "w") as bundle:
        bundle.writestr(filename, inner)
    result = _extract_distribution(
        wrapper, filename, tmp_path / "extracted",
        Settings(_env_file=None, github_metadata_filename="custom-build.json"),
    )
    assert result.metadata.product_id == "package-example"


def test_metadata_filename_defaults_to_requested_product(tmp_path: Path) -> None:
    filename = "example-linux.tar.gz"
    inner = _linux_distribution(tmp_path / filename, "other-product-build.json")
    wrapper = tmp_path / "github-artifact.zip"
    with zipfile.ZipFile(wrapper, "w") as bundle:
        bundle.writestr(filename, inner)
    result = _extract_distribution(
        wrapper, filename, tmp_path / "extracted", Settings(_env_file=None),
        product_key="other-product",
    )
    assert result.metadata.product_id == "package-example"  # validated by the importer
