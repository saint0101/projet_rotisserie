#!/bin/sh
# Sauvegarde de la base PostgreSQL (et des médias une fois par jour) — T-61, ENF-14.
# Lancé chaque heure par le service « backup » (RPO 1 h). Variables : PGHOST, PGUSER,
# PGPASSWORD, PGDATABASE, BACKUP_DIR (/backups), MEDIA_DIR (/media),
# BACKUP_OFFSITE_CMD (copie hors région, ex. « rclone copy /backups s3-paris:rotisserie »).
# Rétention : toutes les sauvegardes 48 h, puis la 1re de chaque jour pendant 30 jours.
set -eu
BACKUP_DIR="${BACKUP_DIR:-/backups}"
MEDIA_DIR="${MEDIA_DIR:-/media}"
STAMP="$(date -u +%Y%m%d-%H%M)"
DAY="$(date -u +%Y%m%d)"
mkdir -p "$BACKUP_DIR/db" "$BACKUP_DIR/media"

part="$BACKUP_DIR/db/.rotisserie-$STAMP.dump.part"
pg_dump --format=custom --no-owner --no-privileges --file="$part"
pg_restore --list "$part" > /dev/null   # l'archive se relit : sinon, échec et alerte
mv "$part" "$BACKUP_DIR/db/rotisserie-$STAMP.dump"

if [ -d "$MEDIA_DIR" ] && [ ! -f "$BACKUP_DIR/media/media-$DAY.tar.gz" ]; then
  tar -czf "$BACKUP_DIR/media/.media-$DAY.part" -C "$MEDIA_DIR" .
  mv "$BACKUP_DIR/media/.media-$DAY.part" "$BACKUP_DIR/media/media-$DAY.tar.gz"
fi

# Rétention
find "$BACKUP_DIR/db" -name 'rotisserie-*.dump' -mtime +30 -exec rm -f {} +
find "$BACKUP_DIR/media" -name 'media-*.tar.gz' -mtime +30 -exec rm -f {} +
for f in $(find "$BACKUP_DIR/db" -name 'rotisserie-*.dump' -mmin +2880 | sort); do
  day="$(basename "$f" | cut -c12-19)"
  first="$(ls "$BACKUP_DIR"/db/rotisserie-"$day"-*.dump | sort | head -n 1)"
  [ "$f" = "$first" ] || rm -f "$f"
done

# Copie hors de la région principale (ENF-14)
if [ -n "${BACKUP_OFFSITE_CMD:-}" ]; then
  sh -c "$BACKUP_OFFSITE_CMD"
fi

date -u +%Y-%m-%dT%H:%M:%SZ > "$BACKUP_DIR/last_success"
echo "Sauvegarde OK : rotisserie-$STAMP.dump"
