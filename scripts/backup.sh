#!/usr/bin/env bash
set -euo pipefail
umask 077
backup_dir="${1:?Usage: scripts/backup.sh /path/to/new-backup-directory}"
mkdir "$backup_dir"
docker compose exec -T db pg_dump -U pionov -d pionov -Fc > "$backup_dir/database.dump"
docker compose exec -T api tar -C /data/media -czf - . > "$backup_dir/media.tar.gz"
(cd "$backup_dir" && shasum -a 256 database.dump media.tar.gz > SHA256SUMS)
printf 'Backup saved: %s\n' "$backup_dir"
