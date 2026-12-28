#!/usr/bin/env bash

# Shared implementation for the local rootless Podman commands.

podman_local_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
podman_local_data_dir="${CYCLONE_LOCAL_DATA_DIR:-$podman_local_root/var/podman-local}"
podman_local_container="${CYCLONE_LOCAL_CONTAINER_NAME:-cyclone-distribution-local}"
podman_local_port="${CYCLONE_LOCAL_PORT:-8081}"
podman_local_image_repository="localhost/cyclone-distribution"
podman_local_marker="$podman_local_data_dir/.cyclone-podman-local"
podman_local_database_dir="$podman_local_data_dir/database"
podman_local_packages_dir="$podman_local_data_dir/packages"
podman_local_temp_dir="$podman_local_data_dir/temp"
podman_local_backups_dir="$podman_local_data_dir/backups"
podman_local_secrets_file="$podman_local_data_dir/cyclone-local.env"
podman_local_ready_url="http://127.0.0.1:$podman_local_port/health/ready"

podman_local_die() {
  echo "$*" >&2
  exit 1
}

podman_local_require_command() {
  command -v "$1" >/dev/null 2>&1 || podman_local_die "Missing required command: $1"
}

podman_local_validate_configuration() {
  [[ "$podman_local_port" =~ ^[0-9]{1,5}$ ]] &&
    ((podman_local_port >= 1 && podman_local_port <= 65535)) ||
    podman_local_die "CYCLONE_LOCAL_PORT must be an integer from 1 to 65535."
  [[ "$podman_local_container" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$ ]] ||
    podman_local_die "CYCLONE_LOCAL_CONTAINER_NAME is invalid."

  local resolved_data resolved_root resolved_home
  resolved_data="$(realpath -m "$podman_local_data_dir")"
  resolved_root="$(realpath -m "$podman_local_root")"
  resolved_home="$(realpath -m "$HOME")"
  [[ "$resolved_data" != "/" && "$resolved_data" != "$resolved_root" && "$resolved_data" != "$resolved_home" ]] ||
    podman_local_die "Refusing unsafe CYCLONE_LOCAL_DATA_DIR: $resolved_data"
  podman_local_data_dir="$resolved_data"
  podman_local_marker="$podman_local_data_dir/.cyclone-podman-local"
  podman_local_database_dir="$podman_local_data_dir/database"
  podman_local_packages_dir="$podman_local_data_dir/packages"
  podman_local_temp_dir="$podman_local_data_dir/temp"
  podman_local_backups_dir="$podman_local_data_dir/backups"
  podman_local_secrets_file="$podman_local_data_dir/cyclone-local.env"
}

podman_local_preflight() {
  for command in podman curl git realpath; do
    podman_local_require_command "$command"
  done
  podman_local_validate_configuration
  local rootless
  rootless="$(podman info --format '{{.Host.Security.Rootless}}' 2>/dev/null)" ||
    podman_local_die "Unable to query Podman. Ensure the rootless Podman service is available."
  [[ "$rootless" == "true" ]] || podman_local_die "This workflow requires rootless Podman."
}

podman_local_initialize_data() {
  mkdir -p "$podman_local_data_dir"
  if [[ ! -e "$podman_local_marker" ]]; then
    if find "$podman_local_data_dir" -mindepth 1 -maxdepth 1 -print -quit | grep -q .; then
      podman_local_die "Refusing to manage non-empty unmarked directory: $podman_local_data_dir"
    fi
    printf 'cyclone-distribution local podman data\n' >"$podman_local_marker"
  fi
  [[ -f "$podman_local_marker" ]] || podman_local_die "Invalid local data marker: $podman_local_marker"
  mkdir -p "$podman_local_database_dir" "$podman_local_packages_dir" \
    "$podman_local_temp_dir" "$podman_local_backups_dir"
  podman_local_initialize_secrets
}

podman_local_initialize_secrets() {
  if [[ -e "$podman_local_secrets_file" || -L "$podman_local_secrets_file" ]]; then
    [[ -f "$podman_local_secrets_file" && ! -L "$podman_local_secrets_file" ]] ||
      podman_local_die "Local environment file must be a regular, non-symlink file: $podman_local_secrets_file"
    chmod 0600 "$podman_local_secrets_file"
    return
  fi

  local temporary source_file="$podman_local_root/.env" key line found_signing=false
  temporary="$(mktemp "$podman_local_data_dir/.cyclone-local.env.XXXXXX")"
  chmod 0600 "$temporary"
  if [[ -f "$source_file" && ! -L "$source_file" ]]; then
    while IFS= read -r line || [[ -n "$line" ]]; do
      key="${line%%=*}"
      case "$key" in
        CYCLONE_CATALOG_PRODUCT_ID|CYCLONE_CATALOG_DISPLAY_NAME|CYCLONE_GITHUB_METADATA_FILENAME|CYCLONE_GITHUB_REPOSITORY|CYCLONE_GITHUB_TOKEN|CYCLONE_PUBLISH_TOKEN|CYCLONE_DOWNLOAD_SIGNING_KEY|CYCLONE_GITHUB_ALLOWED_WORKFLOWS|CYCLONE_GITHUB_LEGACY_PRODUCT_ID)
          printf '%s\n' "$line" >>"$temporary"
          [[ "$key" != "CYCLONE_DOWNLOAD_SIGNING_KEY" ]] || found_signing=true
          ;;
      esac
    done <"$source_file"
  fi
  if [[ "$found_signing" == "false" ]]; then
    printf 'CYCLONE_DOWNLOAD_SIGNING_KEY=%s\n' \
      "$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')" >>"$temporary"
  fi
  mv "$temporary" "$podman_local_secrets_file"
  chmod 0600 "$podman_local_secrets_file"
  echo "Created local container environment: $podman_local_secrets_file"
}

podman_local_require_managed_data() {
  podman_local_validate_configuration
  [[ -f "$podman_local_marker" ]] ||
    podman_local_die "Refusing destructive operation on unmarked directory: $podman_local_data_dir"
}

podman_local_container_exists() {
  podman container exists "$podman_local_container"
}

podman_local_container_running() {
  [[ "$(podman inspect --format '{{.State.Running}}' "$podman_local_container" 2>/dev/null)" == "true" ]]
}

podman_local_env_args=(
  --env-file "$podman_local_secrets_file"
  --env CYCLONE_ENVIRONMENT=development
  --env CYCLONE_LOG_LEVEL=INFO
  --env CYCLONE_LOG_FORMAT=text
  --env CYCLONE_BIND_HOST=0.0.0.0
  --env CYCLONE_BIND_PORT=8081
  --env "CYCLONE_PUBLIC_BASE_URL=http://127.0.0.1:$podman_local_port"
  --env CYCLONE_DATABASE_URL=sqlite:////var/lib/cyclone/database/cyclone.db
  --env CYCLONE_PACKAGE_STORAGE_PATH=/var/lib/cyclone/packages
  --env CYCLONE_TEMP_PATH=/var/lib/cyclone/temp
)

podman_local_refresh_runtime_args() {
  podman_local_env_args=(
    --env-file "$podman_local_secrets_file"
    --env CYCLONE_ENVIRONMENT=development
    --env CYCLONE_LOG_LEVEL=INFO
    --env CYCLONE_LOG_FORMAT=text
    --env CYCLONE_BIND_HOST=0.0.0.0
    --env CYCLONE_BIND_PORT=8081
    --env "CYCLONE_PUBLIC_BASE_URL=http://127.0.0.1:$podman_local_port"
    --env CYCLONE_DATABASE_URL=sqlite:////var/lib/cyclone/database/cyclone.db
    --env CYCLONE_PACKAGE_STORAGE_PATH=/var/lib/cyclone/packages
    --env CYCLONE_TEMP_PATH=/var/lib/cyclone/temp
  )
  podman_local_volume_args=(
    --volume "$podman_local_database_dir:/var/lib/cyclone/database:Z"
    --volume "$podman_local_packages_dir:/var/lib/cyclone/packages:Z"
    --volume "$podman_local_temp_dir:/var/lib/cyclone/temp:Z"
  )
}

podman_local_build_image() {
  local commit tag
  commit="$(git -C "$podman_local_root" rev-parse --short=12 HEAD)"
  tag="local-$commit"
  if [[ -n "$(git -C "$podman_local_root" status --porcelain --untracked-files=normal)" ]]; then
    tag="$tag-dirty-$(date -u +%Y%m%d%H%M%S)-$$"
  fi
  PODMAN_LOCAL_BUILT_IMAGE="$podman_local_image_repository:$tag"
  podman build --tag "$PODMAN_LOCAL_BUILT_IMAGE" --file "$podman_local_root/Containerfile" "$podman_local_root"
}

podman_local_run_job() {
  local image="$1" command="$2"
  podman run --rm \
    --userns=keep-id:uid=10001,gid=10001 \
    "${podman_local_env_args[@]}" \
    "${podman_local_volume_args[@]}" \
    "$image" cyclone "$command"
}

podman_local_start_image() {
  local image="$1"
  podman run --detach \
    --name "$podman_local_container" \
    --userns=keep-id:uid=10001,gid=10001 \
    --publish "127.0.0.1:$podman_local_port:8081" \
    "${podman_local_env_args[@]}" \
    "${podman_local_volume_args[@]}" \
    "$image"
}

podman_local_wait_ready() {
  "$podman_local_root/scripts/wait-for-service.sh" "$podman_local_ready_url"
}

podman_local_print_logs() {
  if podman_local_container_exists; then
    podman logs --tail 200 "$podman_local_container" >&2 || true
  fi
}

podman_local_print_preserved_container_guidance() {
  local reason="$1" image
  image="$(podman inspect --format '{{.ImageName}}' "$podman_local_container" 2>/dev/null || echo unknown)"
  cat >&2 <<EOF
$reason
Container: $podman_local_container
Image:     $image

Inspect logs:
  podman logs --tail 200 $podman_local_container
Retry the same container:
  $podman_local_root/scripts/podman-local-restart.sh
Build an update using this image as the recovery candidate:
  $podman_local_root/scripts/podman-local-update.sh
Remove the container while retaining persistent data:
  $podman_local_root/scripts/podman-local-down.sh

The container will not be replaced implicitly. Reuse the same CYCLONE_LOCAL_* overrides.
EOF
}

podman_local_confirm() {
  local expected="$1" prompt="$2" assume_yes="$3"
  [[ "$assume_yes" == "true" ]] && return 0
  local answer
  read -r -p "$prompt" answer
  [[ "$answer" == "$expected" ]] || podman_local_die "Operation cancelled."
}
