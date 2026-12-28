#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/podman-local-common.sh"

archive=""
assume_yes=false
include_temp=false
for argument in "$@"; do
  case "$argument" in
    --yes) assume_yes=true ;;
    --include-temp) include_temp=true ;;
    --*) podman_local_die "Usage: $0 <archive.tar.gz> [--include-temp] [--yes]" ;;
    *) [[ -z "$archive" ]] || podman_local_die "Usage: $0 <archive.tar.gz> [--include-temp] [--yes]"; archive="$argument" ;;
  esac
done
[[ -n "$archive" ]] || podman_local_die "Usage: $0 <archive.tar.gz> [--include-temp] [--yes]"

podman_local_require_command tar
podman_local_preflight
podman_local_initialize_data
archive="$(realpath -e "$archive")" || podman_local_die "Backup archive was not found."
podman_local_confirm RESTORE "Type RESTORE to replace local database and package data: " "$assume_yes"

stage="$(mktemp -d "$podman_local_data_dir/.restore.XXXXXX")"
cleanup_restore() { rm -rf "$stage"; }
trap cleanup_restore EXIT
while IFS= read -r member; do
  [[ -n "$member" && "$member" != /* && "$member" != *"../"* && "$member" != *"/.." && "$member" != ".." ]] ||
    podman_local_die "Backup contains an unsafe path: $member"
  case "$member" in
    backup-manifest|database|database/*|packages|packages/*|temp|temp/*) ;;
    *) podman_local_die "Backup contains an unexpected member: $member" ;;
  esac
done < <(tar -tzf "$archive")
tar -xzf "$archive" -C "$stage" --no-same-owner --no-same-permissions backup-manifest database packages
[[ -f "$stage/backup-manifest" ]] || podman_local_die "Backup manifest is missing."
grep -qx 'format=1' "$stage/backup-manifest" || podman_local_die "Unsupported backup format."
[[ -d "$stage/database" && -d "$stage/packages" ]] || podman_local_die "Backup data is incomplete."
archive_has_temp="$(sed -n 's/^include_temp=//p' "$stage/backup-manifest")"
if [[ "$include_temp" == "true" ]]; then
  [[ "$archive_has_temp" == "true" ]] || podman_local_die "Backup does not include temp data."
  tar -xzf "$archive" -C "$stage" --no-same-owner --no-same-permissions temp
fi
if find "$stage" \( -type l -o \( ! -type f ! -type d \) \) -print -quit | grep -q .; then
  podman_local_die "Backup contains unsupported filesystem entries."
fi

safety_backup="$podman_local_backups_dir/pre-restore-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
"$podman_local_root/scripts/podman-local-backup.sh" "$safety_backup" >/dev/null
was_running=false
if podman_local_container_exists && podman_local_container_running; then
  was_running=true
  podman stop "$podman_local_container" >/dev/null
fi
rm -rf "$podman_local_database_dir" "$podman_local_packages_dir" "$podman_local_temp_dir"
mv "$stage/database" "$podman_local_database_dir"
mv "$stage/packages" "$podman_local_packages_dir"
if [[ "$include_temp" == "true" ]]; then
  mv "$stage/temp" "$podman_local_temp_dir"
else
  mkdir -p "$podman_local_temp_dir"
fi
if [[ "$was_running" == "true" ]]; then
  podman start "$podman_local_container" >/dev/null
  if ! podman_local_wait_ready; then
    podman_local_print_logs
    podman stop "$podman_local_container" >/dev/null 2>&1 || true
    echo "Restored data did not pass readiness; service was left stopped." >&2
    echo "Pre-restore safety backup: $safety_backup" >&2
    exit 1
  fi
fi
trap - EXIT
rm -rf "$stage"
echo "Restore completed. Pre-restore safety backup: $safety_backup"
