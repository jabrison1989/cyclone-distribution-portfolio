#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pid_file="$root/var/cyclone-dev.pid"
[[ -f "$pid_file" ]] || { echo "No Cyclone development PID file found." >&2; exit 1; }
pid="$(<"$pid_file")"
if kill -0 "$pid" 2>/dev/null && ps -p "$pid" -o command= | grep -q "cyclone"; then
  kill "$pid"
fi
rm -f "$pid_file"
