import json
import logging

from django.conf import settings

from apps.core.logging import JsonFormatter


def test_locale_and_timezone():
    assert settings.LANGUAGE_CODE == "fr"
    assert settings.TIME_ZONE == "Africa/Abidjan"
    assert settings.USE_TZ is True


def test_primary_keys_and_custom_user():
    assert settings.DEFAULT_AUTO_FIELD == "django.db.models.BigAutoField"
    assert settings.AUTH_USER_MODEL == "accounts.User"


def test_json_formatter_outputs_one_json_line():
    record = logging.LogRecord(
        "rotisserie", logging.INFO, __file__, 1, "Commande %s", ("042",), None
    )
    line = JsonFormatter().format(record)
    payload = json.loads(line)
    assert payload["message"] == "Commande 042"
    assert payload["level"] == "INFO"
    assert "\n" not in line


def test_channel_layer_read_timeout_outlasts_channels_wait():
    """Le délai de lecture Redis doit dépasser l'attente bloquante de Channels, sinon chaque
    WebSocket inactive plante au bout de 5 s (constaté en prod le 15/12/2026)."""
    from channels_redis.core import RedisChannelLayer

    from config.settings import base

    host = base.CHANNEL_LAYERS["default"]["CONFIG"]["hosts"][0]
    assert host["address"] == base.REDIS_URL
    assert host["socket_timeout"] > RedisChannelLayer.brpop_timeout
