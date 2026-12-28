#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/podman-local-common.sh"

seed=false
[[ "${1:-}" == "--seed" ]] && seed=true
[[ $# -le 1 && ( $# -eq 0 || "$seed" == "true" ) ]] || podman_local_die "Usage: $0 [--seed]"

podman_local_preflight
podman_local_initialize_data
podman_local_refresh_runtime_args
podman_local_container_exists || podman_local_die "No local container exists; use podman-local-up.sh first."
previous_image_id="$(podman inspect --format '{{.Image}}' "$podman_local_container")"
previous_image_name="$(podman inspect --format '{{.ImageName}}' "$podman_local_container")"
podman_local_build_image
new_image="$PODMAN_LOCAL_BUILT_IMAGE"

print_recovery_guidance() {
  cat >&2 <<EOF
The service has been left stopped. Persistent data and built images were retained.
Container:      $podman_local_container (absent)
New image:      $new_image
Previous image: $previous_image_name ($previous_image_id)
Data:           $podman_local_data_dir
No migration downgrade was attempted.

Manual recovery:
  1. Review the logs printed above.
  2. Inspect the images with:
       podman image inspect $new_image
       podman image inspect $previous_image_id
  3. Check the SQLite Alembic revision in $podman_local_database_dir/cyclone.db.
  4. Fix application/schema compatibility, then run:
       $podman_local_root/scripts/podman-local-up.sh
  5. Restore a known-good backup first if schema-level recovery is required.
Reuse the same CYCLONE_LOCAL_* overrides for every recovery command.
EOF
}

restart_existing_or_stop() {
  local context="$1"
  if ! podman start "$podman_local_container" >/dev/null; then
    echo "$context Prior container could not be started." >&2
    print_recovery_guidance
    return 1
  fi
  if podman_local_wait_ready; then
    echo "$context Prior image is ready." >&2
    return 0
  fi
  echo "$context Prior image did not become ready." >&2
  podman_local_print_logs
  podman stop "$podman_local_container" >/dev/null 2>&1 || true
  print_recovery_guidance
  return 1
}

podman stop "$podman_local_container" >/dev/null
if ! podman_local_run_job "$new_image" migrate; then
  echo "Migration failed; the existing container was not replaced." >&2
  restart_existing_or_stop "Migration failed." || true
  exit 1
fi
if [[ "$seed" == "true" ]] && ! podman_local_run_job "$new_image" seed-local; then
  echo "Local seed failed after migrations; restarting the prior image against the current schema." >&2
  restart_existing_or_stop "Seed failed after a successful migration." || true
  exit 1
fi

podman rm "$podman_local_container" >/dev/null
new_started=false
if podman_local_start_image "$new_image" >/dev/null; then
  new_started=true
else
  echo "New image could not be started: $new_image" >&2
fi
if [[ "$new_started" == "true" ]] && podman_local_wait_ready; then
  echo "Updated Cyclone to $new_image"
  exit 0
fi

echo "New image failed to start or reach readiness: $new_image" >&2
podman_local_print_logs
podman rm --force "$podman_local_container" >/dev/null 2>&1 || true
echo "Attempting prior image $previous_image_name ($previous_image_id) against the current migrated schema." >&2
prior_started=false
if podman_local_start_image "$previous_image_id" >/dev/null; then
  prior_started=true
else
  echo "Prior image could not be started against the current schema." >&2
fi
if [[ "$prior_started" == "true" ]] && podman_local_wait_ready; then
  echo "Update failed; application rollback succeeded because the prior image is ready against the current schema." >&2
  echo "No migration downgrade was attempted." >&2
  exit 1
fi

echo "Prior image also failed readiness against the current schema." >&2
podman_local_print_logs
podman rm --force "$podman_local_container" >/dev/null 2>&1 || true
print_recovery_guidance
exit 1
