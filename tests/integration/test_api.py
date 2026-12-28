from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime

import httpx
from pydantic import SecretStr

from cyclone_distribution.db.models import Build, Package, Product, ReleaseChannel
from cyclone_distribution.db.session import get_session_factory
from cyclone_distribution.main import create_app


def request(app, path: str, **kwargs):
    async def send_request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.get(path, **kwargs)

    return asyncio.run(send_request())


def post(app, path: str, **kwargs):
    async def send_request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.post(path, **kwargs)

    return asyncio.run(send_request())


def test_health_and_latest_release_response(seeded_settings) -> None:
    app = create_app(seeded_settings)
    seeded_settings.ensure_runtime_directories()
    response = request(app, "/health/ready", headers={"X-Request-ID": "test-request-1"})
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "test-request-1"
    release = request(
        app,
        "/api/v1/products/package-example/releases/latest",
        params={"channel": "demo", "platform": "linux-x86_64", "launcher_version": "0.1.0"},
    )
    assert release.status_code == 200
    assert release.json()["product_id"] == "package-example"
    assert release.json()["channel"] == "demo"
    assert release.json()["published_at"].endswith("Z")
    assert set(release.json()["packages"]) == {"linux-x86_64"}
    assert (
        release.json()["packages"]["linux-x86_64"]["filename"]
        == "package-example-linux-x86_64.tar.gz"
    )
    assert "url" not in release.json()["packages"]["linux-x86_64"]
    assert (
        "storage_key" not in release.text and "id" not in release.json()["packages"]["linux-x86_64"]
    )
    windows_release = request(
        app,
        "/api/v1/products/package-example/releases/latest",
        params={"channel": "demo", "platform": "windows-x86_64", "launcher_version": "0.1.0"},
    )
    assert windows_release.status_code == 200
    assert (
        windows_release.json()["packages"]["windows-x86_64"]["filename"]
        == "package-example-windows-x86_64.zip"
    )

    old_launcher = request(
        app,
        "/api/v1/products/package-example/releases/latest",
        params={"channel": "demo", "platform": "linux-x86_64", "launcher_version": "0.0.1"},
    )
    assert old_launcher.status_code == 200
    assert old_launcher.json()["minimum_launcher_version"] == "0.1.0"


def test_api_safe_error_contract(seeded_settings) -> None:
    app = create_app(seeded_settings)
    seeded_settings.ensure_runtime_directories()
    missing = request(
        app,
        "/api/v1/products/missing/releases/latest",
        params={"channel": "demo", "platform": "linux-x86_64", "launcher_version": "0.1.0"},
        headers={"X-Request-ID": "safe-error-1"},
    )
    assert missing.status_code == 404
    assert missing.json()["error"] == {
        "code": "product_not_found",
        "message": "Product was not found.",
        "request_id": "safe-error-1",
    }
    malformed = request(
        app,
        "/api/v1/products/package-example/releases/latest",
        params={"channel": "bad", "platform": "linux-x86_64", "launcher_version": "0.1.0"},
    )
    assert malformed.status_code == 422
    assert malformed.json()["error"]["code"] == "validation_error"


def test_products_have_independent_release_versions(seeded_settings) -> None:
    with get_session_factory(seeded_settings)() as session, session.begin():
        launcher = Product(
            product_key="package-example-launcher",
            display_name="Package Example Launcher",
            is_active=True,
        )
        session.add(launcher)
        session.flush()
        channel = ReleaseChannel(
            product_id=launcher.id,
            channel_key="demo",
            display_name="Demo",
            is_active=True,
        )
        session.add(channel)
        session.flush()
        build = Build(
            product_id=launcher.id,
            channel_id=channel.id,
            version="9.8.7",
            display_version="v9.8.7-demo",
            build_id="abcdef123456",
            minimum_launcher_version="0.1.0",
            published_at=datetime(2026, 7, 19, tzinfo=UTC),
            is_approved=True,
            is_active=True,
        )
        session.add(build)
        session.flush()
        session.add(
            Package(
                build_id=build.id,
                platform_key="linux-x86_64",
                filename="package-example-launcher-linux-x86_64.tar.gz",
                storage_key="package-example-launcher/demo/9.8.7/launcher.tar.gz",
                sha256="c" * 64,
                size_bytes=987654,
                content_type="application/gzip",
                is_available=True,
            )
        )

    app = create_app(seeded_settings)
    params = {
        "channel": "demo",
        "platform": "linux-x86_64",
        "launcher_version": "0.1.0",
    }
    game = request(app, "/api/v1/products/package-example/releases/latest", params=params)
    launcher = request(app, "/api/v1/products/package-example-launcher/releases/latest", params=params)

    assert game.status_code == launcher.status_code == 200
    assert game.json()["version"] == "0.1.9"
    assert launcher.json()["version"] == "9.8.7"
    assert set(launcher.json()["packages"]) == {"linux-x86_64"}


def test_signed_download_grant_and_scoped_delivery(seeded_settings) -> None:
    seeded_settings.download_signing_key = SecretStr("test-only-signing-key")
    seeded_settings.public_base_url = "http://test"
    payloads = {
        "linux-x86_64": b"linux-tar-gzip-package",
        "windows-x86_64": b"PK\x03\x04windows-zip-package",
    }
    with get_session_factory(seeded_settings)() as session, session.begin():
        for platform, payload in payloads.items():
            package = session.query(Package).filter_by(platform_key=platform).one()
            package.sha256 = hashlib.sha256(payload).hexdigest()
            package.size_bytes = len(payload)
            path = seeded_settings.package_storage_path / package.storage_key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)

    app = create_app(seeded_settings)
    download_paths: dict[str, str] = {}
    expected_headers = {
        "linux-x86_64": (
            "application/gzip",
            'attachment; filename="package-example-linux-x86_64.tar.gz"',
        ),
        "windows-x86_64": (
            "application/zip",
            'attachment; filename="package-example-windows-x86_64.zip"',
        ),
    }
    for platform, payload in payloads.items():
        grant = post(
            app,
            "/api/v1/products/package-example/downloads",
            json={
                "channel": "demo",
                "build_id": "abcdef123456",
                "platform": platform,
                "launcher_version": "0.1.0",
            },
        )
        assert grant.status_code == 200
        download_path = grant.json()["url"].removeprefix("http://test")
        download_paths[platform] = download_path
        downloaded = request(app, download_path)
        assert downloaded.status_code == 200
        assert downloaded.content == payload
        assert downloaded.headers["content-type"] == expected_headers[platform][0]
        assert downloaded.headers["content-disposition"] == expected_headers[platform][1]
        assert downloaded.headers["etag"] == f'"{hashlib.sha256(payload).hexdigest()}"'

    download_path = download_paths["linux-x86_64"]
    wrong_scope = download_path.replace("linux-x86_64/download", "windows-x86_64/download")
    assert request(app, wrong_scope).status_code == 403
    token = download_path.rsplit("=", 1)[1]
    tampered = (
        download_path.rsplit("=", 1)[0] + "=" + token[:-1] + ("A" if token[-1] != "A" else "B")
    )
    assert request(app, tampered).status_code == 403
