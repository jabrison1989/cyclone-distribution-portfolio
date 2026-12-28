#!/usr/bin/env bash
set -euo pipefail
url="${1:-http://127.0.0.1:8081/health/ready}"
attempts="${2:-30}"
for ((i = 1; i <= attempts; i++)); do
  if curl --fail --silent --show-error "$url" >/dev/null; then
    exit 0
  fi
  sleep 1
done
echo "Service did not become ready: $url" >&2
exit 1
