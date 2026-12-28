from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from alembic.script import ScriptDirectory

from cyclone_distribution import cli


def test_packaged_migrations_are_independent_of_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    config = cli._alembic_config()
    script = ScriptDirectory.from_config(config)

    assert Path(script.dir).resolve() == (Path(cli.__file__).resolve().parent / "db" / "migrations")
    assert script.get_current_head() == "20260719_0002"


def test_missing_packaged_migrations_fail_clearly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing_cli = tmp_path / "installed" / "cyclone_distribution" / "cli.py"
    monkeypatch.setattr(cli, "__file__", str(missing_cli))

    with pytest.raises(RuntimeError, match="Packaged Alembic migration directory is unavailable"):
        cli._alembic_config()


def test_serve_disables_query_string_access_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["cyclone", "serve"])
    monkeypatch.setattr(cli, "get_settings", lambda: Mock(bind_host="127.0.0.1", bind_port=8081))
    application = object()
    monkeypatch.setattr(cli, "create_app", lambda settings: application)
    run = Mock()
    monkeypatch.setattr(cli.uvicorn, "run", run)

    cli.main()

    run.assert_called_once_with(
        application, host="127.0.0.1", port=8081, reload=False, access_log=False
    )
