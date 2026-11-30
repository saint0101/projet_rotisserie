"""Vérification des dépendances (base de données, Redis) pour /health/."""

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


def health_report() -> dict[str, CheckStatus]:
    return {"database": check_database(), "redis": check_redis()}
