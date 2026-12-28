#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/podman-local-common.sh"

[[ $# -eq 0 ]] || podman_local_die "Usage: $0"
podman_local_preflight
podman_local_container_exists || podman_local_die "Container $podman_local_container does not exist."
podman restart "$podman_local_container" >/dev/null
if ! podman_local_wait_ready; then
  podman_local_print_logs
  podman_local_die "Container restarted but did not become ready."
fi
echo "Cyclone restarted and is ready."
