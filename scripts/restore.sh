#!/bin/sh
# Restauration de la base depuis une sauvegarde (T-61, RTO 4 h). ⚠ Remplace les données.
# Usage : restore.sh /backups/db/rotisserie-AAAAMMJJ-HHMM.dump --oui
# Arrêter d'abord web, worker et beat (voir docs/SAUVEGARDES.md).
set -eu
dump="${1:-}"
if [ -z "$dump" ] || [ ! -f "$dump" ]; then
  echo "Usage : $0 <fichier.dump> --oui" >&2
  ls -1t "${BACKUP_DIR:-/backups}/db" 2>/dev/null | head -n 5 >&2 || true
  exit 2
fi
if [ "${2:-}" != "--oui" ]; then
  echo "Cette commande remplace la base « ${PGDATABASE:-?} » par $dump. Relancez avec --oui." >&2
  exit 3
fi
pg_restore --list "$dump" > /dev/null
pg_restore --clean --if-exists --no-owner --no-privileges --single-transaction \
  --dbname="$PGDATABASE" "$dump"
echo "Base restaurée depuis $dump. Relancer : migrate, puis web, worker et beat."
