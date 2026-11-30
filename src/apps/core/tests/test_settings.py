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
