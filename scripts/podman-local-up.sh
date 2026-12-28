#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/podman-local-common.sh"

seed=false
seed_catalog=false
[[ "${1:-}" == "--seed" ]] && seed=true
[[ "${1:-}" == "--seed-catalog" ]] && seed_catalog=true
[[ $# -le 1 && ( $# -eq 0 || "$seed" == "true" || "$seed_catalog" == "true" ) ]] ||
  podman_local_die "Usage: $0 [--seed|--seed-catalog]"

podman_local_preflight
podman_local_initialize_data
podman_local_refresh_runtime_args
if podman_local_container_exists; then
  if podman_local_container_running; then
    podman_local_die "Container $podman_local_container is already running; use restart, update, or down first."
  fi
  podman_local_print_preserved_container_guidance \
    "A stopped local Cyclone container already exists; refusing to replace its diagnostics."
  exit 1
fi
podman_local_build_image
podman_local_run_job "$PODMAN_LOCAL_BUILT_IMAGE" migrate
[[ "$seed" == "false" ]] || podman_local_run_job "$PODMAN_LOCAL_BUILT_IMAGE" seed-local
[[ "$seed_catalog" == "false" ]] || podman_local_run_job "$PODMAN_LOCAL_BUILT_IMAGE" seed-catalog
podman_local_start_image "$PODMAN_LOCAL_BUILT_IMAGE" >/dev/null
if ! podman_local_wait_ready; then
  podman_local_print_logs
  podman stop "$podman_local_container" >/dev/null 2>&1 || true
  podman_local_print_preserved_container_guidance \
    "Local Cyclone failed readiness. The failed container was stopped and preserved."
  exit 1
fi
echo "Cyclone is ready at http://127.0.0.1:$podman_local_port"
