#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/podman-local-common.sh"

assume_yes=false
[[ "${1:-}" == "--yes" ]] && assume_yes=true
[[ $# -le 1 && ( $# -eq 0 || "$assume_yes" == "true" ) ]] || podman_local_die "Usage: $0 [--yes]"
podman_local_preflight
podman_local_require_managed_data
podman_local_confirm RESET "Type RESET to delete local database, package, and temp data: " "$assume_yes"
if podman_local_container_exists; then
  podman rm --force "$podman_local_container" >/dev/null
fi
rm -rf "$podman_local_database_dir" "$podman_local_packages_dir" "$podman_local_temp_dir"
mkdir -p "$podman_local_database_dir" "$podman_local_packages_dir" "$podman_local_temp_dir"
echo "Local runtime data was reset. Backups were retained at $podman_local_backups_dir"
