#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Run once per minute from cron. Do not combine with the scheduler profile.
docker compose exec -T api uv run --frozen python -c 'from backend.app.extensions.worker import recover, expire_reservations; expire_reservations(); recover()'
