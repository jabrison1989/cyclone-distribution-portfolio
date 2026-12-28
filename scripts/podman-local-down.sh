#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/podman-local-common.sh"

[[ $# -eq 0 ]] || podman_local_die "Usage: $0"
podman_local_preflight
if podman_local_container_exists; then
  podman rm --force "$podman_local_container" >/dev/null
  echo "Removed local Cyclone container; persistent data was retained at $podman_local_data_dir"
else
  echo "Local Cyclone container is already absent; persistent data was retained."
fi
