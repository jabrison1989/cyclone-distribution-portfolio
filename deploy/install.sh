#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
config_dir="$HOME/.config/cyclone-distribution"
data_dir="$HOME/.local/share/cyclone-distribution"
unit_dir="$HOME/.config/containers/systemd"
env_file="$config_dir/cyclone.env"
state_file="$data_dir/deployment.env"
for command in podman systemctl curl git; do command -v "$command" >/dev/null || { echo "Missing required command: $command" >&2; exit 1; }; done
[[ "$(id -un)" == "cyclone" ]] || { echo "Run this as the dedicated cyclone user." >&2; exit 1; }
mkdir -p "$config_dir" "$data_dir"/{database,packages,temp} "$unit_dir"
chmod 700 "$config_dir" "$data_dir"
if [[ ! -e "$env_file" ]]; then cp "$root/deploy/cyclone-distribution.env.example" "$env_file"; chmod 600 "$env_file"; fi
host_port="$(sed -n 's/^CYCLONE_HOST_PORT=//p' "$env_file" | tail -n 1)"
[[ "$host_port" =~ ^[0-9]{1,5}$ ]] && ((host_port >= 1 && host_port <= 65535)) || { echo "Invalid CYCLONE_HOST_PORT" >&2; exit 1; }
tag="$(git -C "$root" rev-parse --short=12 HEAD)"
image="localhost/cyclone-distribution:$tag"
podman build -t "$image" -f "$root/Containerfile" "$root"
sed -e "s/__IMAGE_TAG__/$tag/g" -e "s/__HOST_PORT__/$host_port/g" "$root/deploy/cyclone-distribution.container" >"$unit_dir/cyclone-distribution.container"
podman run --rm --userns=keep-id:uid=10001,gid=10001 --env-file "$env_file" -v "$data_dir/database:/var/lib/cyclone/database" -v "$data_dir/packages:/var/lib/cyclone/packages" -v "$data_dir/temp:/var/lib/cyclone/temp" "$image" cyclone migrate
printf 'DEPLOYED_COMMIT=%s\nACTIVE_IMAGE_TAG=%s\nPREVIOUS_IMAGE_TAG=\n' "$(git -C "$root" rev-parse HEAD)" "$tag" >"$state_file"
systemctl --user daemon-reload
systemctl --user start cyclone-distribution.service
"$root/scripts/wait-for-service.sh" "http://127.0.0.1:$host_port/health/ready"
systemctl --user --no-pager status cyclone-distribution.service
echo "Active image: $image"
