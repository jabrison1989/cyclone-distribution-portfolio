#!/usr/bin/env bash
set -euo pipefail
data_dir="$HOME/.local/share/cyclone-distribution"
unit="$HOME/.config/containers/systemd/cyclone-distribution.container"
systemctl --user stop cyclone-distribution.service 2>/dev/null || true
rm -f "$unit"
systemctl --user daemon-reload
if [[ "${1:-}" == "--purge-data" ]]; then
  echo "This will remove: $data_dir/database, $data_dir/packages, $data_dir/temp, and $HOME/.config/cyclone-distribution/cyclone.env"
  read -r -p "Type PURGE to continue: " confirmation
  [[ "$confirmation" == "PURGE" ]] || { echo "Purge cancelled."; exit 1; }
  rm -rf "$data_dir/database" "$data_dir/packages" "$data_dir/temp" "$HOME/.config/cyclone-distribution"
fi
