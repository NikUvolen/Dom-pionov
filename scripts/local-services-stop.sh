#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Only the dedicated development processes started for this workspace.
if [[ -f .runtime/postgres/postmaster.pid ]]; then
  pg_ctl -D .runtime/postgres stop -m fast
fi
