"""Vérification des dépendances (base de données, Redis, fraîcheur des sauvegardes) pour /health/.

La sonde est surveillée de l'extérieur (UptimeRobot, toutes les minutes) : une erreur alerte le
gérant et le prestataire en 5 min ou moins (ENF-05)."""

from typing import Literal

import redis
from django.conf import settings
from django.db import connection

CheckStatus = Literal["ok", "error"]


def check_database() -> CheckStatus:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return "error"
    return "ok"


def check_redis() -> CheckStatus:
    try:
        client = redis.Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1
        )
        client.ping()
    except Exception:
        return "error"
    return "ok"


def check_backup() -> CheckStatus:
    from apps.continuity.backups import status

    return "ok" if status().is_fresh else "error"


def health_report() -> dict[str, CheckStatus]:
    report = {"database": check_database(), "redis": check_redis()}
    if settings.BACKUP_DIR:  # suivi seulement là où le service de sauvegarde tourne
        report["backup"] = check_backup()
    return report
