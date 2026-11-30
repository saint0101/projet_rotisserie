from unittest import mock

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_health_ok_when_database_and_redis_answer(client):
    with mock.patch("apps.core.health.check_redis", return_value="ok"):
        response = client.get(reverse("core:health"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}
    assert "no-cache" in response["Cache-Control"]


def test_health_503_when_redis_is_down(client, settings):
    settings.REDIS_URL = "redis://127.0.0.1:1/0"  # port fermé

    response = client.get(reverse("core:health"))

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "error"}


def test_health_503_when_database_is_down(client):
    with (
        mock.patch("apps.core.health.check_redis", return_value="ok"),
        mock.patch("apps.core.health.connection.cursor", side_effect=Exception("db down")),
    ):
        response = client.get(reverse("core:health"))

    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "error"


def test_health_refuses_post(client):
    assert client.post(reverse("core:health")).status_code == 405


def test_health_answers_head_requests_for_uptime_monitors(client):
    with mock.patch("apps.core.health.check_redis", return_value="ok"):
        assert client.head(reverse("core:health")).status_code == 200
