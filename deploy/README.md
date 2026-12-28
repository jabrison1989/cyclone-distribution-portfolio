# Production rootless Podman deployment

These assets are for the production server model. For a current-user, repository-local
workflow without systemd or lingering, use the local Podman commands documented in the
root [README](../README.md#local-rootless-podman-deployment).

Use a dedicated `cyclone` Linux user with rootless Podman, cgroup v2, subordinate UID/GID mappings, and user systemd lingering enabled by an administrator (`loginctl enable-linger cyclone`). Place a private-repository read-only deploy key or GitHub App credential in the user account, never in this repository or container image.

```bash
./deploy/install.sh
./deploy/update.sh
systemctl --user status cyclone-distribution.service
journalctl --user -u cyclone-distribution.service
./deploy/teardown.sh
```

Persistent data is under `~/.local/share/cyclone-distribution/`; the server-only environment file is `~/.config/cyclone-distribution/cyclone.env` (mode `0600`). The service binds the host loopback port configured by `CYCLONE_HOST_PORT`; put a reverse proxy in front later if external access is required.

Publishing and downloads require separate `CYCLONE_PUBLISH_TOKEN` and
`CYCLONE_DOWNLOAD_SIGNING_KEY` values. GitHub ingestion additionally requires the
repository, workflow allowlist, and a server-only Actions-read token shown in the
environment example. These values remain in the external environment file and are
never included in package/database backups.

Production updates migrate the database before restarting the Quadlet. If the new
image fails readiness, `deploy/update.sh` re-points the unit to the previous image
when one is recorded, but it never downgrades the schema. That restart is a recovery
attempt, not a success report: verify both `systemctl --user status` and
`/health/ready` before declaring recovery. Resolve application/schema compatibility
or restore a separately managed database backup if the previous image cannot run
against the current schema.

Manual validation: build the image, run the explicit migration command, start the generated Quadlet, call `/health/ready`, restart it, verify data remains, run an update, then run non-destructive teardown and recreate the service.
