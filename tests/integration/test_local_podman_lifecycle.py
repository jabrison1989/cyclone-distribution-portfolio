from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUN_PODMAN = os.environ.get("CYCLONE_RUN_PODMAN_TESTS") == "1"

pytestmark = [
    pytest.mark.podman,
    pytest.mark.skipif(not RUN_PODMAN, reason="set CYCLONE_RUN_PODMAN_TESTS=1 to run"),
    pytest.mark.skipif(shutil.which("podman") is None, reason="Podman is not installed"),
]


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def run_script(
    repository: Path,
    name: str,
    env: dict[str, str],
    *arguments: str,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(repository / "scripts" / name), *arguments],
        cwd=repository,
        env=env,
        check=check,
        text=True,
        capture_output=True,
    )


def latest_status(port: int) -> int:
    query = urllib.parse.urlencode(
        {
            "channel": "demo",
            "platform": "linux-x86_64",
            "launcher_version": "0.1.0",
        }
    )
    url = f"http://127.0.0.1:{port}/api/v1/products/package-example/releases/latest?{query}"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            json.load(response)
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def test_complete_local_podman_lifecycle(tmp_path: Path) -> None:
    podman_info = subprocess.run(
        ["podman", "info", "--format", "{{.Host.Security.Rootless}}"],
        check=False,
        text=True,
        capture_output=True,
    )
    if podman_info.returncode != 0 or podman_info.stdout.strip() != "true":
        pytest.skip("rootless Podman is unavailable")

    port = available_port()
    data_dir = tmp_path / "podman-data"
    container = f"cyclone-distribution-test-{os.getpid()}"
    repository = tmp_path / "repository"
    shutil.copytree(
        ROOT,
        repository,
        ignore=shutil.ignore_patterns(
            ".git",
            ".venv",
            ".pytest_cache",
            ".ruff_cache",
            "__pycache__",
            "var",
            ".env",
        ),
    )
    (repository / ".env").write_text(
        "CYCLONE_GITHUB_REPOSITORY=example/game\n"
        "CYCLONE_GITHUB_TOKEN=fake-integration-github-token\n"
        "CYCLONE_PUBLISH_TOKEN=fake-integration-publish-token\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=repository, check=True)
    subprocess.run(["git", "add", "."], cwd=repository, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Cyclone Test",
            "-c",
            "user.email=cyclone-test@example.invalid",
            "commit",
            "-qm",
            f"isolated lifecycle {container}",
        ],
        cwd=repository,
        check=True,
    )
    image_prefix = subprocess.run(
        ["git", "rev-parse", "--short=12", "HEAD"],
        cwd=repository,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
    env = os.environ | {
        "CYCLONE_LOCAL_PORT": str(port),
        "CYCLONE_LOCAL_DATA_DIR": str(data_dir),
        "CYCLONE_LOCAL_CONTAINER_NAME": container,
    }
    backup = tmp_path / "backup.tar.gz"
    completed = False
    try:
        run_script(repository, "podman-local-up.sh", env, "--seed")
        local_env = data_dir / "cyclone-local.env"
        assert local_env.is_file()
        assert oct(local_env.stat().st_mode & 0o777) == "0o600"
        for variable in (
            "CYCLONE_GITHUB_REPOSITORY",
            "CYCLONE_GITHUB_TOKEN",
            "CYCLONE_PUBLISH_TOKEN",
            "CYCLONE_DOWNLOAD_SIGNING_KEY",
        ):
            check = subprocess.run(
                ["podman", "exec", container, "sh", "-c", f'test -n "${{{variable}:-}}"'],
                check=False,
                capture_output=True,
                text=True,
            )
            assert check.returncode == 0
        assert latest_status(port) == 200
        package_sentinel = data_dir / "packages" / "persistent-package.txt"
        package_sentinel.write_text("persistent package data")

        run_script(repository, "podman-local-restart.sh", env)
        assert latest_status(port) == 200
        assert package_sentinel.read_text() == "persistent package data"

        run_script(repository, "podman-local-update.sh", env)
        assert latest_status(port) == 200
        assert package_sentinel.read_text() == "persistent package data"

        copied_main = repository / "src/cyclone_distribution/main.py"
        original_main = copied_main.read_text()
        readiness_definition = "    async def ready() -> HealthResponse:\n"
        assert readiness_definition in original_main
        copied_main.write_text(
            original_main.replace(
                readiness_definition,
                readiness_definition
                + '        raise RuntimeError("intentional Podman rollback test failure")\n',
                1,
            )
        )
        failed_update = run_script(
            repository,
            "podman-local-update.sh",
            env,
            check=False,
        )
        assert failed_update.returncode == 1
        diagnostics = failed_update.stdout + failed_update.stderr
        assert "application rollback succeeded" in diagnostics
        assert "No migration downgrade was attempted" in diagnostics
        assert latest_status(port) == 200
        copied_main.write_text(original_main)

        (data_dir / "temp" / "disposable.txt").write_text("discard me")
        run_script(repository, "podman-local-backup.sh", env, str(backup))
        with tarfile.open(backup) as archive:
            names = archive.getnames()
        assert any(name.startswith("database/") for name in names)
        assert "packages/persistent-package.txt" in names
        assert not any(name.startswith("temp") for name in names)
        assert "cyclone-local.env" not in names

        run_script(repository, "podman-local-down.sh", env)
        assert (data_dir / "database" / "cyclone.db").is_file()
        run_script(repository, "podman-local-up.sh", env)
        assert latest_status(port) == 200
        assert package_sentinel.read_text() == "persistent package data"

        run_script(repository, "podman-local-reset.sh", env, "--yes")
        assert local_env.is_file()
        assert not package_sentinel.exists()
        run_script(repository, "podman-local-up.sh", env)
        assert latest_status(port) == 404
        run_script(repository, "podman-local-down.sh", env)
        run_script(repository, "podman-local-restore.sh", env, str(backup), "--yes")
        assert list((data_dir / "temp").iterdir()) == []
        assert package_sentinel.read_text() == "persistent package data"
        run_script(repository, "podman-local-up.sh", env)
        assert latest_status(port) == 200
        completed = True
    finally:
        subprocess.run(
            [str(repository / "scripts" / "podman-local-down.sh")],
            cwd=repository,
            env=env,
            check=False,
            text=True,
            capture_output=True,
        )
        if completed:
            images = subprocess.run(
                [
                    "podman",
                    "images",
                    "--filter",
                    f"reference=localhost/cyclone-distribution:local-{image_prefix}*",
                    "--format",
                    "{{.Id}}",
                ],
                check=False,
                text=True,
                capture_output=True,
            ).stdout.split()
            if images:
                subprocess.run(
                    ["podman", "image", "rm", *sorted(set(images))],
                    check=False,
                    text=True,
                    capture_output=True,
                )
