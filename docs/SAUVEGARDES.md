# Sauvegardes, restauration et supervision (T-61, ENF-05, ENF-14)

Objectifs du CDC : **perte maximale 1 h de données (RPO)**, **remise en service en 4 h ou moins (RTO)**,
copies conservées 30 jours dont une hors de la région principale, test de restauration mensuel.

## Ce qui est en place

| Élément | Où | Fréquence |
|---|---|---|
| Dump PostgreSQL (`pg_dump -Fc`), relu par `pg_restore --list` | `scripts/backup.sh` → `/backups/db/rotisserie-AAAAMMJJ-HHMM.dump` | toutes les heures (h+5) |
| Archive des médias (photos du catalogue) | `/backups/media/media-AAAAMMJJ.tar.gz` | 1 fois par jour |
| Rétention | toutes les sauvegardes 48 h, puis la 1re de chaque jour pendant 30 jours | à chaque passage |
| Copie hors région | commande `BACKUP_OFFSITE_CMD` (ex. `rclone copy /backups s3-paris:rotisserie`) | à chaque passage |
| Test de restauration | `scripts/restore_test.sh` : restaure le dernier dump dans une base temporaire, compte commandes et justificatifs, supprime la base | le 1er du mois, 4 h 30 |
| Témoins | `/backups/last_success`, `/backups/last_restore_test`, journal `/backups/backup.log` | — |

Le service `backup` de `compose.yaml` (image `postgres:16-alpine`, `crond`) exécute ces scripts.
En dev il ne démarre pas avec `make up` (profil `backup`) : `make backup`, `make restore-test`.

## Supervision (alerte en 5 min ou moins)

- `GET /health/` répond 200 si la base, Redis **et la sauvegarde** sont bons, 503 sinon.
  La sauvegarde est jugée en retard au-delà de `BACKUP_MAX_AGE_HOURS` (2 h par défaut).
  Le contrôle n'est actif que si `BACKUP_DIR` est défini (le volume `backups` monté en lecture seule
  dans le conteneur web).
- Un moniteur externe (UptimeRobot, contrôle toutes les minutes) appelle `/health/` et prévient
  le gérant et le prestataire par e-mail et SMS au 1er échec confirmé.
- L'écran « En direct » du gérant affiche aussi l'état de la dernière sauvegarde.

Variables d'environnement (web) : `BACKUP_DIR=/backups`, `BACKUP_MAX_AGE_HOURS=2`.
Variables (service backup) : `PGHOST`, `PGUSER`, `PGPASSWORD`, `PGDATABASE`, `BACKUP_DIR`, `MEDIA_DIR`,
`BACKUP_OFFSITE_CMD`.

## Restaurer (RTO 4 h)

1. Prévenir l'équipe : passage au **mode papier** (écran « Ressaisie », bouton « Déclarer une panne »).
2. Arrêter l'application : `docker compose stop web worker beat`.
3. Choisir la sauvegarde : `ls -lt /backups/db | head` (ou la rapatrier depuis la copie hors région).
4. Restaurer : `docker compose --profile backup run --rm --entrypoint /scripts/restore.sh backup /backups/db/rotisserie-AAAAMMJJ-HHMM.dump --oui`
5. Médias si besoin : `tar -xzf /backups/media/media-AAAAMMJJ.tar.gz -C ./media`.
6. Relancer : `docker compose up -d web worker beat`, puis `docker compose exec web python manage.py migrate`.
7. Vérifier `/health/`, l'écran « En direct », le dernier justificatif émis.
8. Ressaisir les bons papier de la période perdue (au plus 1 h + la durée de la panne), avec leur heure réelle.

> Les justificatifs déjà numérotés après la sauvegarde restaurée seront renumérotés : noter les
> numéros envoyés aux clients pendant l'heure perdue (journal `backup.log` et WhatsApp) et en faire
> état à l'expert-comptable (RG-09).

## Exercice de bascule

À faire avant la mise en service (ENF-07) puis chaque mois : `make restore-test` (ou le test
automatique du 1er) et une simulation de panne avec ressaisie de 3 bons.
