#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/podman-local-common.sh"

podman_local_preflight
podman_local_container_exists || podman_local_die "Container $podman_local_container does not exist."
if [[ "${1:-}" == "-f" || "${1:-}" == "--follow" ]]; then
  [[ $# -eq 1 ]] || podman_local_die "Usage: $0 [-f|--follow]"
  exec podman logs --follow --tail 200 "$podman_local_container"
fi
[[ $# -eq 0 ]] || podman_local_die "Usage: $0 [-f|--follow]"
exec podman logs --tail 200 "$podman_local_container"
