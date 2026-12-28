from __future__ import annotations

import io
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = sorted((ROOT / "scripts").glob("podman-local-*.sh"))


def script(name: str) -> str:
    return (ROOT / "scripts" / name).read_text()


def test_local_podman_scripts_have_valid_bash_syntax() -> None:
    assert SCRIPTS
    for path in SCRIPTS:
        subprocess.run(["bash", "-n", str(path)], check=True)


def test_local_runtime_contract_is_rootless_loopback_and_persistent() -> None:
    common = script("podman-local-common.sh")
    assert "--userns=keep-id:uid=10001,gid=10001" in common
    assert '--publish "127.0.0.1:$podman_local_port:8081"' in common
    assert "sqlite:////var/lib/cyclone/database/cyclone.db" in common
    assert "/var/lib/cyclone/packages:Z" in common
    assert "/var/lib/cyclone/temp:Z" in common
    assert "EnvironmentFile" not in common
    assert '--env-file "$podman_local_secrets_file"' in common
    assert "CYCLONE_DOWNLOAD_SIGNING_KEY" in common
    assert "chmod 0600" in common


def test_up_and_update_run_explicit_commands_and_readiness() -> None:
    up = script("podman-local-up.sh")
    update = script("podman-local-update.sh")
    assert 'podman_local_run_job "$PODMAN_LOCAL_BUILT_IMAGE" migrate' in up
    assert 'podman_local_run_job "$PODMAN_LOCAL_BUILT_IMAGE" seed-local' in up
    assert "podman_local_wait_ready" in up
    assert "stopped and preserved" in up
    assert "refusing to replace its diagnostics" in up
    assert "podman_local_print_preserved_container_guidance" in up
    assert 'podman_local_run_job "$new_image" migrate' in update
    assert "previous_image_id" in update
    assert "prior image is ready against the current schema" in update
    assert "service has been left stopped" in update
    assert "application rollback succeeded" in update
    assert "Container:" in update
    assert "No migration downgrade was attempted" in update
    assert "cyclone downgrade" not in update
    assert "alembic downgrade" not in update


def test_backup_restore_and_teardown_data_policy() -> None:
    backup = script("podman-local-backup.sh")
    restore = script("podman-local-restore.sh")
    down = script("podman-local-down.sh")
    reset = script("podman-local-reset.sh")
    assert "members=(backup-manifest database packages)" in backup
    assert "--include-temp" in backup and "--include-temp" in restore
    assert 'mkdir -p "$podman_local_temp_dir"' in restore
    assert "pre-restore-" in restore
    assert "rm -rf" not in down
    assert "podman_local_require_managed_data" in reset
    assert "podman_local_confirm RESET" in reset


def test_backup_and_restore_default_excludes_temp(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_podman = fake_bin / "podman"
    fake_podman.write_text(
        "#!/usr/bin/env bash\n"
        'if [[ "${1:-}" == info ]]; then echo true; exit 0; fi\n'
        'if [[ "${1:-}" == container && "${2:-}" == exists ]]; then exit 1; fi\n'
        "exit 0\n"
    )
    fake_podman.chmod(0o755)
    data = tmp_path / "data"
    env = os.environ | {
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "CYCLONE_LOCAL_DATA_DIR": str(data),
        "CYCLONE_LOCAL_CONTAINER_NAME": "cyclone-test-backup",
    }
    backup = tmp_path / "backup.tar.gz"

    data.mkdir()
    (data / ".cyclone-podman-local").write_text("test marker")
    for directory in ("database", "packages", "temp", "backups"):
        (data / directory).mkdir()
    (data / "database" / "cyclone.db").write_text("database")
    (data / "packages" / "package.zip").write_text("package")
    (data / "temp" / "discard.txt").write_text("temp")
    subprocess.run(
        [str(ROOT / "scripts/podman-local-backup.sh"), str(backup)],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    with tarfile.open(backup) as archive:
        names = archive.getnames()
    assert "database/cyclone.db" in names
    assert "packages/package.zip" in names
    assert not any(name.startswith("temp") for name in names)
    assert "cyclone-local.env" not in names

    (data / "database" / "cyclone.db").write_text("changed")
    subprocess.run(
        [str(ROOT / "scripts/podman-local-restore.sh"), str(backup), "--yes"],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert (data / "database" / "cyclone.db").read_text() == "database"
    assert list((data / "temp").iterdir()) == []
    safety_backups = list((data / "backups").glob("pre-restore-*.tar.gz"))
    assert len(safety_backups) == 1


def test_local_environment_bootstraps_once_and_becomes_canonical(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    scripts = repository / "scripts"
    shutil.copytree(ROOT / "scripts", scripts)
    source_env = repository / ".env"
    source_env.write_text(
        "CYCLONE_GITHUB_REPOSITORY=example/game\n"
        "CYCLONE_GITHUB_TOKEN=fake-token-one\n"
        "CYCLONE_PUBLISH_TOKEN=fake-publisher\n"
        "UNRELATED=value\n"
    )
    data = tmp_path / "state"
    command = (
        f'export CYCLONE_LOCAL_DATA_DIR="{data}"; '
        f'source "{scripts / "podman-local-common.sh"}"; '
        "podman_local_validate_configuration; podman_local_initialize_data"
    )
    subprocess.run(["bash", "-c", command], check=True, capture_output=True, text=True)
    local_env = data / "cyclone-local.env"
    contents = local_env.read_text()
    assert "CYCLONE_GITHUB_REPOSITORY=example/game" in contents
    assert "CYCLONE_GITHUB_TOKEN=fake-token-one" in contents
    assert "CYCLONE_PUBLISH_TOKEN=fake-publisher" in contents
    assert "CYCLONE_DOWNLOAD_SIGNING_KEY=" in contents
    assert "UNRELATED" not in contents
    assert local_env.stat().st_mode & 0o777 == 0o600

    source_env.write_text("CYCLONE_GITHUB_TOKEN=fake-token-two\n")
    subprocess.run(["bash", "-c", command], check=True, capture_output=True, text=True)
    assert local_env.read_text() == contents


def test_restore_rejects_unsafe_archive_members_before_overwrite(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_podman = fake_bin / "podman"
    fake_podman.write_text(
        "#!/usr/bin/env bash\n"
        'if [[ "${1:-}" == info ]]; then echo true; exit 0; fi\n'
        'if [[ "${1:-}" == container && "${2:-}" == exists ]]; then exit 1; fi\n'
        "exit 0\n"
    )
    fake_podman.chmod(0o755)
    data = tmp_path / "data"
    data.mkdir()
    (data / ".cyclone-podman-local").write_text("test marker")
    for directory in ("database", "packages", "temp", "backups"):
        (data / directory).mkdir()
    database = data / "database" / "cyclone.db"
    database.write_text("keep-me")
    env = os.environ | {
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "CYCLONE_LOCAL_DATA_DIR": str(data),
        "CYCLONE_LOCAL_CONTAINER_NAME": "cyclone-test-unsafe-restore",
    }

    archives: list[Path] = []
    for name, member_name, member_type, link_name in (
        ("traversal", "database/../../escape", tarfile.REGTYPE, ""),
        ("unexpected", "secrets/value", tarfile.REGTYPE, ""),
        ("symlink", "packages/link", tarfile.SYMTYPE, "package.zip"),
        ("fifo", "packages/fifo", tarfile.FIFOTYPE, ""),
    ):
        archive_path = tmp_path / f"{name}.tar.gz"
        with tarfile.open(archive_path, "w:gz") as archive:
            if name in {"symlink", "fifo"}:
                for directory in ("database", "packages"):
                    info = tarfile.TarInfo(directory)
                    info.type = tarfile.DIRTYPE
                    archive.addfile(info)
                manifest = tarfile.TarInfo("backup-manifest")
                manifest_data = b"format=1\ninclude_temp=false\n"
                manifest.size = len(manifest_data)
                archive.addfile(manifest, io.BytesIO(manifest_data))
            member = tarfile.TarInfo(member_name)
            member.type = member_type
            member.linkname = link_name
            archive.addfile(member)
        archives.append(archive_path)

    for archive_path in archives:
        result = subprocess.run(
            [str(ROOT / "scripts/podman-local-restore.sh"), str(archive_path), "--yes"],
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0, archive_path.name
        assert database.read_text() == "keep-me"
        assert not list((data / "backups").glob("pre-restore-*.tar.gz"))
