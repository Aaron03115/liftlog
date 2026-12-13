#!/usr/bin/env bash
# Compare a restored database with the database it was backed up from.
#
# Usage: scripts/verify_backup.sh SOURCE_URL RESTORED_URL
#
# Fails if the restored copy is missing tables or is at a different migration. Row counts are
# printed side by side; the source may have changed since the backup, so a difference there is a
# warning, not a failure. Fails if the restored copy has no exercises, since every real database
# has the shared catalog.
#
# Optional: PG_IMAGE (default postgres:17), DOCKER_NETWORK (default host).
set -euo pipefail

source_url=${1:?Usage: scripts/verify_backup.sh SOURCE_URL RESTORED_URL}
restored_url=${2:?Usage: scripts/verify_backup.sh SOURCE_URL RESTORED_URL}

query() {  # query URL SQL
    docker run --rm --network "${DOCKER_NETWORK:-host}" -e URL="$1" -e SQL="$2" \
        "${PG_IMAGE:-postgres:17}" sh -c \
        'exec psql --no-psqlrc --tuples-only --no-align --set ON_ERROR_STOP=1 --dbname "$URL" --command "$SQL"'
}

tables_sql="select table_name from information_schema.tables
            where table_schema = 'public' and table_type = 'BASE TABLE' order by 1"
source_tables=$(query "$source_url" "$tables_sql")
restored_tables=$(query "$restored_url" "$tables_sql")
if [ "$source_tables" != "$restored_tables" ]; then
    echo "::error::Tables differ. Source: ${source_tables//$'\n'/ }. Restored: ${restored_tables//$'\n'/ }."
    exit 1
fi

source_version=$(query "$source_url" "select version_num from alembic_version")
restored_version=$(query "$restored_url" "select version_num from alembic_version")
if [ "$source_version" != "$restored_version" ]; then
    echo "::error::Migration differs. Source: $source_version. Restored: $restored_version."
    exit 1
fi
echo "Migration: $restored_version"

printf '%-18s %10s %10s\n' table source restored
for table in $source_tables; do
    source_rows=$(query "$source_url" "select count(*) from \"$table\"")
    restored_rows=$(query "$restored_url" "select count(*) from \"$table\"")
    printf '%-18s %10s %10s\n' "$table" "$source_rows" "$restored_rows"
    if [ "$source_rows" != "$restored_rows" ]; then
        echo "::warning::$table has $source_rows rows now and $restored_rows in the backup"
    fi
    if [ "$table" = "exercises" ] && [ "$restored_rows" = "0" ]; then
        echo "::error::The restored database has no exercises"
        exit 1
    fi
done
echo "Backup verified"
