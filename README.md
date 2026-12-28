# Cyclone Distribution

Product-agnostic release-discovery API with SQLAlchemy persistence,
explicit Alembic migrations, authenticated GitHub Actions artifact ingestion,
signed package delivery, and rootless Podman deployment.

Cyclone separates launcher-facing release discovery from authenticated publishing.
The API owns release metadata, artifact validation, package storage, and download
authorization; launcher clients do not connect directly to the database.
This repository is a standalone portfolio edition. The included local fixtures
are synthetic and do not contain real distributable builds.

## Architecture

```mermaid
flowchart LR
    Launcher --> API[FastAPI /api/v1]
    Publisher[GitHub Actions publisher] --> API
    API --> Services[Release and import services]
    Services --> DB[(SQLAlchemy database)]
    Services --> Packages[Local package storage]
    Services --> Artifacts[GitHub Actions artifacts]
```

See [Security](SECURITY.md) before connecting a real publisher or exposing a live service.

## Local development

```bash
python -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
alembic upgrade head
cyclone seed-local
cyclone serve
```

Check the application's readiness and query the included example release:

```bash
curl http://127.0.0.1:8081/health/ready
curl 'http://127.0.0.1:8081/api/v1/products/package-example/releases/latest?channel=demo&platform=linux-x86_64&launcher_version=0.1.0'
```

Interactive API documentation is available at `http://127.0.0.1:8081/docs`.

The public release-discovery contract is documented in
[docs/api-v1-release-discovery.md](docs/api-v1-release-discovery.md).

Run the non-Podman test suite locally with:

```bash
.venv/bin/python -m pytest -m 'not podman'
```

## Migrations

```bash
alembic upgrade head
alembic downgrade -1
alembic current
```

See [deploy/README.md](deploy/README.md) for the rootless Podman deployment foundation.

## Local rootless Podman deployment

The local container workflow runs under the current Linux account. It does not use
systemd, lingering, or the dedicated production `cyclone` account. On first use it
copies only the supported GitHub/publisher values from the checkout's `.env` into
`var/podman-local/cyclone-local.env`, generates a download-signing key when needed,
and sets mode `0600`. That local file is canonical after bootstrap; edit it directly
when credentials change. It is not backed up or reset with database/package data.
Install rootless Podman, then start either the catalog-only or fixture deployment:

```bash
./scripts/podman-local-up.sh --seed
./scripts/podman-local-status.sh
./scripts/podman-local-logs.sh -f
```

Use `--seed-catalog` for the real publishing workflow. It provisions
`package-example`/`demo` and its required Linux and Windows platforms without inventing a
release. The existing `--seed` option retains the deterministic synthetic fixture.
For another product, configure `CYCLONE_CATALOG_PRODUCT_ID` and
`CYCLONE_CATALOG_DISPLAY_NAME` before running `--seed-catalog`;
`--seed` always provisions the synthetic example.

The API is available at `http://127.0.0.1:8081` by default. Override only the host
port when another local service already uses it:

```bash
CYCLONE_LOCAL_PORT=9081 ./scripts/podman-local-up.sh --seed
```

If startup fails readiness, the script prints recent logs and preserves the failed
container in a stopped state. It reports the container name, image, and exact
commands for inspecting logs, retrying, updating, or explicitly removing it. A
later `up` refuses to replace that evidence: use `restart` to retry the same image,
`update` to build a replacement while retaining it as the recovery candidate, or
`down` to remove it while preserving data. Reuse the same `CYCLONE_LOCAL_*`
overrides with every recovery command.

Use the same `CYCLONE_LOCAL_PORT` value for later commands. Runtime data is stored
in the ignored `var/podman-local/` directory. Database and package data persist
across container removal and replacement; temp data is disposable.

```bash
./scripts/podman-local-restart.sh
./scripts/podman-local-update.sh
./scripts/podman-local-down.sh
./scripts/podman-local-up.sh
```

Updates run migrations explicitly before starting the new application image. If
the new image fails readiness, the workflow tries the prior image against the
current schema. It reports rollback only if that image becomes ready; migrations
are never downgraded automatically. If both images fail, their logs are printed,
the service is left stopped, database and package data remain intact, and the
script prints the image-inspection, schema-check, restart, and backup-restore
commands needed for manual recovery.

Backups include the SQLite database and package directory by default. Temp data can
be included for troubleshooting, but a normal restore recreates it empty.

```bash
backup="$(./scripts/podman-local-backup.sh)"
./scripts/podman-local-restore.sh "$backup"

./scripts/podman-local-backup.sh /tmp/cyclone-with-temp.tar.gz --include-temp
./scripts/podman-local-restore.sh /tmp/cyclone-with-temp.tar.gz --include-temp
```

`down` never deletes persistent data. `reset` deletes the managed database,
packages, and temp directories after confirmation while retaining backup archives:

```bash
./scripts/podman-local-down.sh
./scripts/podman-local-reset.sh
```

For isolated automation, `CYCLONE_LOCAL_DATA_DIR` and
`CYCLONE_LOCAL_CONTAINER_NAME` may override their defaults. Destructive commands
require the workflow's marker file and reject broad paths such as `/`, the checkout
root, or the user's home directory.

GitHub publishing accepts only authenticated notifications for configured successful
workflow runs, downloads the matching artifact server-side, validates its ZIP and
embedded build metadata, and records provenance. A build remains unpublished until
every required platform has been imported. Launchers request a short-lived signed
grant from `POST /api/v1/products/{product_id}/downloads`; permanent publisher,
GitHub, and signing secrets never go to clients.

Run the real container lifecycle test explicitly on a rootless-Podman Linux host:

```bash
CYCLONE_RUN_PODMAN_TESTS=1 pytest -m podman tests/integration/test_local_podman_lifecycle.py
```
