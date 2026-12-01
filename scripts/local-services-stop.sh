#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Only the dedicated development processes started for this workspace.
if [[ -f .runtime/postgres/postmaster.pid ]]; then
  pg_ctl -D .runtime/postgres stop -m fast
fi
if redis-cli -h 127.0.0.1 -p 56379 ping >/dev/null 2>&1; then
  redis-cli -h 127.0.0.1 -p 56379 shutdown save
fi
