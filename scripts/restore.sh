#!/usr/bin/env bash
set -euo pipefail
backup_dir="${1:?Usage: scripts/restore.sh backup-directory NEW_DATABASE}"
restore_db="${2:?Specify a NEW isolated database name}"
if [[ ! "$restore_db" =~ ^restore_[a-zA-Z0-9_]+$ ]]; then
  echo 'Database name must start with restore_ and contain only letters, digits or underscore.' >&2
  exit 2
fi
(cd "$backup_dir" && shasum -a 256 -c SHA256SUMS)
docker compose exec -T db createdb -U pionov "$restore_db"
docker compose exec -T db pg_restore -U pionov -d "$restore_db" --no-owner --exit-on-error < "$backup_dir/database.dump"
mkdir "$backup_dir/restored-media"
tar -xzf "$backup_dir/media.tar.gz" -C "$backup_dir/restored-media"
printf 'Restored isolated DB %s and media to %s/restored-media. Verify before switching the application.\n' "$restore_db" "$backup_dir"
