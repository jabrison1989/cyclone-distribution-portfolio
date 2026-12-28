#!/usr/bin/env bash
set -euo pipefail
allow_dirty=false
[[ "${1:-}" == "--allow-dirty" ]] && allow_dirty=true
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
config_dir="$HOME/.config/cyclone-distribution"
data_dir="$HOME/.local/share/cyclone-distribution"
unit_dir="$HOME/.config/containers/systemd"
env_file="$config_dir/cyclone.env"
state_file="$data_dir/deployment.env"
[[ -f "$env_file" ]] || { echo "Missing server environment file." >&2; exit 1; }
if [[ "$allow_dirty" != true ]] && [[ -n "$(git -C "$root" status --porcelain)" ]]; then echo "Refusing dirty worktree; use --allow-dirty to override." >&2; exit 1; fi
ref_type="$(sed -n 's/^CYCLONE_DEPLOY_REF_TYPE=//p' "$env_file" | tail -n 1)"
ref="$(sed -n 's/^CYCLONE_DEPLOY_REF=//p' "$env_file" | tail -n 1)"
git -C "$root" fetch --tags origin
if [[ "$ref_type" == "branch" ]]; then git -C "$root" checkout "$ref" && git -C "$root" pull --ff-only origin "$ref"; elif [[ "$ref_type" == "tag" ]]; then git -C "$root" checkout --detach "$ref"; else echo "CYCLONE_DEPLOY_REF_TYPE must be branch or tag." >&2; exit 1; fi
previous_tag="$(sed -n 's/^ACTIVE_IMAGE_TAG=//p' "$state_file" 2>/dev/null | tail -n 1 || true)"
host_port="$(sed -n 's/^CYCLONE_HOST_PORT=//p' "$env_file" | tail -n 1)"
tag="$(git -C "$root" rev-parse --short=12 HEAD)"; image="localhost/cyclone-distribution:$tag"
podman build -t "$image" -f "$root/Containerfile" "$root"
podman run --rm --userns=keep-id:uid=10001,gid=10001 --env-file "$env_file" -v "$data_dir/database:/var/lib/cyclone/database" -v "$data_dir/packages:/var/lib/cyclone/packages" -v "$data_dir/temp:/var/lib/cyclone/temp" "$image" cyclone migrate
sed -e "s/__IMAGE_TAG__/$tag/g" -e "s/__HOST_PORT__/$host_port/g" "$root/deploy/cyclone-distribution.container" >"$unit_dir/cyclone-distribution.container"
systemctl --user daemon-reload; systemctl --user restart cyclone-distribution.service
if ! "$root/scripts/wait-for-service.sh" "http://127.0.0.1:$host_port/health/ready"; then
  if [[ -n "$previous_tag" ]]; then sed -e "s/__IMAGE_TAG__/$previous_tag/g" -e "s/__HOST_PORT__/$host_port/g" "$root/deploy/cyclone-distribution.container" >"$unit_dir/cyclone-distribution.container"; systemctl --user daemon-reload; systemctl --user restart cyclone-distribution.service; fi
  echo "Update failed; migrations were not downgraded." >&2; exit 1
fi
printf 'DEPLOYED_COMMIT=%s\nACTIVE_IMAGE_TAG=%s\nPREVIOUS_IMAGE_TAG=%s\n' "$(git -C "$root" rev-parse HEAD)" "$tag" "$previous_tag" >"$state_file"
echo "Deployed commit $(git -C "$root" rev-parse HEAD), image $image"
