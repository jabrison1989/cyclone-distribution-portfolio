from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_container_and_quadlet_keep_runtime_configuration_external() -> None:
    containerfile = (ROOT / "Containerfile").read_text()
    quadlet = (ROOT / "deploy/cyclone-distribution.container").read_text()
    assert "cyclone-distribution[postgres]" in containerfile
    assert ".env" in (ROOT / ".containerignore").read_text()
    assert "EnvironmentFile=" in quadlet
    assert "PublishPort=127.0.0.1:" in quadlet


def test_deployment_scripts_use_ready_and_non_destructive_default() -> None:
    install = (ROOT / "deploy/install.sh").read_text()
    update = (ROOT / "deploy/update.sh").read_text()
    teardown = (ROOT / "deploy/teardown.sh").read_text()
    assert "/health/ready" in install and "/health/ready" in update
    assert "--purge-data" in teardown


def test_local_and_production_deployments_remain_separate() -> None:
    production = (ROOT / "deploy/install.sh").read_text()
    local = (ROOT / "scripts/podman-local-common.sh").read_text()
    assert '[[ "$(id -un)" == "cyclone" ]]' in production
    assert "systemctl --user" in production
    assert "systemctl" not in local
    assert "loginctl" not in local
    assert "CYCLONE_LOCAL_DATA_DIR" in local
