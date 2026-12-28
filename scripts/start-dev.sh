#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pid_file="$root/var/cyclone-dev.pid"
log_file="$root/var/cyclone-dev.log"
if [[ -f "$pid_file" ]] && kill -0 "$(<"$pid_file")" 2>/dev/null; then
  echo "Cyclone development service is already running." >&2
  exit 1
fi
cd "$root"
alembic upgrade head
mkdir -p var
nohup cyclone serve >"$log_file" 2>&1 &
echo "$!" >"$pid_file"
"$root/scripts/wait-for-service.sh"
