"""Suivi des sauvegardes (T-61, ENF-14) : la sonde /health/ alerte si la sauvegarde est trop vieille."""

import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.continuity.backups import status


def write(path, moment):
    (path / "last_success").write_text(moment.strftime("%Y-%m-%dT%H:%M:%SZ"))


def test_not_configured_means_not_checked(settings, client, db):
    settings.BACKUP_DIR = ""
    assert not status().configured
    assert "backup" not in client.get(reverse("core:health")).json()["checks"]


@pytest.mark.django_db
def test_fresh_and_stale_backups(settings, tmp_path, client):
    settings.BACKUP_DIR = str(tmp_path)
    settings.BACKUP_MAX_AGE_HOURS = 2
    assert not status().is_fresh  # aucun fichier
    write(tmp_path, dt.datetime.now(dt.UTC) - dt.timedelta(minutes=50))
    (tmp_path / "last_restore_test").write_text("2026-12-01T04:30:00Z commandes=24")
    current = status()
    assert current.is_fresh
    assert "commandes=24" in current.last_restore_test
    assert current.last_success < timezone.now()
    write(tmp_path, dt.datetime.now(dt.UTC) - dt.timedelta(hours=3))
    response = client.get(reverse("core:health"))
    assert response.status_code == 503
    assert response.json()["checks"]["backup"] == "error"
