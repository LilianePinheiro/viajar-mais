#!/bin/sh
# Cópia do banco em backups/. Mantém as 14 mais recentes. Sugestão de cron: 0 3 * * * /caminho/deploy/backup.sh
set -eu
cd "$(dirname "$0")/.."
umask 077
mkdir -p backups
f="backups/viajar-$(date +%Y%m%d-%H%M%S).dump"
docker compose exec -T db pg_dump -U viajar -Fc viajar > "$f.tmp"
mv "$f.tmp" "$f"
ls -1t backups/viajar-*.dump | tail -n +15 | xargs -r rm --
echo "$f"
