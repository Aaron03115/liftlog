#!/usr/bin/env bash
# Decrypt a backup made by backup_database.sh and restore it into a database.
#
# Usage: TARGET_URL=... BACKUP_PASSPHRASE=... scripts/restore_database.sh BACKUP.dump.gpg
#
# Refuses to restore into a database that already has tables, unless FORCE=1, so it can't
# overwrite production by accident. Stops at the first error.
#
# Optional: PG_IMAGE (default postgres:17), DOCKER_NETWORK (default host), FORCE=1.
set -euo pipefail

: "${TARGET_URL:?Set TARGET_URL to the database to restore into}"
: "${BACKUP_PASSPHRASE:?Set BACKUP_PASSPHRASE to decrypt the backup}"
backup=${1:?Usage: scripts/restore_database.sh BACKUP.dump.gpg}
image=${PG_IMAGE:-postgres:17}
network=${DOCKER_NETWORK:-host}

tables=$(docker run --rm --network "$network" -e TARGET_URL "$image" sh -c \
    'exec psql --no-psqlrc --tuples-only --no-align --dbname "$TARGET_URL" --command \
     "select count(*) from information_schema.tables where table_schema = '"'"'public'"'"'"')
if [ "$tables" != "0" ] && [ "${FORCE:-0}" != "1" ]; then
    echo "The target database already has $tables tables. Set FORCE=1 to replace them." >&2
    exit 1
fi

gpg --batch --quiet --decrypt --pinentry-mode loopback --passphrase-fd 3 "$backup" \
    3<<<"$BACKUP_PASSPHRASE" |
    docker run --rm -i --network "$network" -e TARGET_URL "$image" sh -c \
        'exec pg_restore --no-owner --no-privileges --clean --if-exists --exit-on-error \
         --dbname "$TARGET_URL"'

echo "Restored $backup"
