#!/usr/bin/env bash
# Dump a PostgreSQL database and encrypt the dump.
#
# Usage: DATABASE_URL=... BACKUP_PASSPHRASE=... scripts/backup_database.sh OUTPUT.dump.gpg
#
# The dump is pg_dump's custom format (compressed, restorable with pg_restore), without owner or
# privilege statements so it restores into any database. It is encrypted with AES-256 using
# BACKUP_PASSPHRASE before it touches disk, because backups contain users' emails and password
# hashes. pg_dump runs from the postgres image so its version matches the server's.
#
# Optional: PG_IMAGE (default postgres:17), DOCKER_NETWORK (default host).
set -euo pipefail

: "${DATABASE_URL:?Set DATABASE_URL to the database to back up}"
: "${BACKUP_PASSPHRASE:?Set BACKUP_PASSPHRASE to encrypt the backup}"
output=${1:?Usage: scripts/backup_database.sh OUTPUT.dump.gpg}

docker run --rm --network "${DOCKER_NETWORK:-host}" -e DATABASE_URL "${PG_IMAGE:-postgres:17}" \
    sh -c 'exec pg_dump --format=custom --no-owner --no-privileges --dbname "$DATABASE_URL"' |
    gpg --batch --yes --quiet --symmetric --cipher-algo AES256 \
        --pinentry-mode loopback --passphrase-fd 3 --output "$output" 3<<<"$BACKUP_PASSPHRASE"

echo "Wrote $output ($(wc -c <"$output" | tr -d ' ') bytes, encrypted)"
