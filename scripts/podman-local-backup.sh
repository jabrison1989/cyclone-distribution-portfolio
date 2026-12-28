#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/podman-local-common.sh"

include_temp=false
archive=""
for argument in "$@"; do
  case "$argument" in
    --include-temp) include_temp=true ;;
    --*) podman_local_die "Usage: $0 [archive.tar.gz] [--include-temp]" ;;
    *) [[ -z "$archive" ]] || podman_local_die "Usage: $0 [archive.tar.gz] [--include-temp]"; archive="$argument" ;;
  esac
done

podman_local_require_command tar
podman_local_preflight
podman_local_initialize_data
[[ -n "$archive" ]] || archive="$podman_local_backups_dir/cyclone-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
archive="$(realpath -m "$archive")"
mkdir -p "$(dirname "$archive")"
[[ "$archive" != "$podman_local_database_dir"/* && "$archive" != "$podman_local_packages_dir"/* && "$archive" != "$podman_local_temp_dir"/* ]] ||
  podman_local_die "Backup archive cannot be placed inside a data directory."

was_running=false
if podman_local_container_exists && podman_local_container_running; then
  was_running=true
  podman stop "$podman_local_container" >/dev/null
fi
manifest="$podman_local_data_dir/backup-manifest"
cleanup_backup() {
  rm -f "$manifest"
  if [[ "$was_running" == "true" ]] && podman_local_container_exists && ! podman_local_container_running; then
    podman start "$podman_local_container" >/dev/null || true
  fi
}
trap cleanup_backup EXIT
printf 'format=1\ninclude_temp=%s\ncreated_at=%s\n' "$include_temp" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >"$manifest"
members=(backup-manifest database packages)
[[ "$include_temp" == "false" ]] || members+=(temp)
tar -czf "$archive" -C "$podman_local_data_dir" "${members[@]}"
rm -f "$manifest"
if [[ "$was_running" == "true" ]]; then
  podman start "$podman_local_container" >/dev/null
  podman_local_wait_ready
fi
trap - EXIT
echo "$archive"
