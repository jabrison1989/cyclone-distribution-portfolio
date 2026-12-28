"""Cyclone command-line entry point."""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config

from cyclone_distribution.core.config import get_settings
from cyclone_distribution.db.session import get_session_factory
from cyclone_distribution.main import create_app
from cyclone_distribution.services.seed_service import seed_catalog, seed_local


def _alembic_config() -> Config:
    migration_directory = Path(__file__).resolve().parent / "db" / "migrations"
    if not (migration_directory / "env.py").is_file():
        raise RuntimeError(
            f"Packaged Alembic migration directory is unavailable: {migration_directory}"
        )
    config = Config()
    config.set_main_option("script_location", str(migration_directory))
    return config


def main() -> None:
    parser = argparse.ArgumentParser(prog="cyclone")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("serve")
    subcommands.add_parser("migrate")
    subcommands.add_parser("seed-local")
    subcommands.add_parser("seed-catalog")
    args = parser.parse_args()
    settings = get_settings()
    if args.command == "serve":
        uvicorn.run(
            create_app(settings),
            host=settings.bind_host,
            port=settings.bind_port,
            reload=False,
            # The application's request middleware logs paths without query strings.
            # Uvicorn access logs would expose short-lived download tokens in URLs.
            access_log=False,
        )
    elif args.command == "migrate":
        command.upgrade(_alembic_config(), "head")
    elif args.command == "seed-local":
        with get_session_factory(settings)() as session, session.begin():
            seed_local(session)
    elif args.command == "seed-catalog":
        with get_session_factory(settings)() as session, session.begin():
            seed_catalog(session, settings.catalog_product_id, settings.catalog_display_name)
