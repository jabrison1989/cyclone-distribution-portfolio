#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/podman-local-common.sh"

podman_local_preflight
echo "Data: $podman_local_data_dir"
echo "Environment: $podman_local_secrets_file"
echo "URL:  http://127.0.0.1:$podman_local_port"
if ! podman_local_container_exists; then
  echo "Container: absent"
  exit 0
fi
podman inspect --format 'Container: {{.Name}}\nState: {{.State.Status}}\nImage: {{.ImageName}}\nCreated: {{.Created}}' "$podman_local_container"
if curl --fail --silent "$podman_local_ready_url" >/dev/null 2>&1; then
  echo "Readiness: ready"
else
  echo "Readiness: not ready"
fi
