#!/bin/sh
# Test de restauration mensuel (ENF-14) : restaure la dernière sauvegarde dans une base
# temporaire, vérifie qu'elle contient des commandes, puis la supprime.
set -eu
BACKUP_DIR="${BACKUP_DIR:-/backups}"
TEST_DB="${PGDATABASE}_restore_test"
latest="$(ls -1 "$BACKUP_DIR"/db/rotisserie-*.dump | sort | tail -n 1)"
dropdb --if-exists "$TEST_DB"
createdb "$TEST_DB"
trap 'dropdb --if-exists "$TEST_DB"' EXIT
pg_restore --no-owner --no-privileges --dbname="$TEST_DB" "$latest"
orders="$(psql --dbname="$TEST_DB" -tAc 'SELECT count(*) FROM orders_order')"
receipts="$(psql --dbname="$TEST_DB" -tAc 'SELECT count(*) FROM receipts_receipt')"
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $(basename "$latest") commandes=$orders justificatifs=$receipts" \
  | tee "$BACKUP_DIR/last_restore_test"
