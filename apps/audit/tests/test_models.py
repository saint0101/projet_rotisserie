"""Journal d'audit immuable (EF-55, ENF-15)."""

import datetime as dt

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.audit.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db


def make_entry(actor=None, **kwargs):
    data = {
        "actor": actor,
        "action": AuditAction.PRICE_CHANGE,
        "target_type": "catalog.ProductPrice",
        "target_id": "1",
        "target_repr": "Poulet entier · direct",
        "before": {"amount": 6000},
        "after": {"amount": 6500},
    }
    data.update(kwargs)
    return AuditLog.objects.create(**data)


def test_entry_keeps_author_date_before_and_after(manager):
    entry = make_entry(manager)
    entry.refresh_from_db()
    assert entry.actor == manager
    assert entry.at is not None
    assert (entry.before, entry.after) == ({"amount": 6000}, {"amount": 6500})


def test_orm_refuses_any_change():
    entry = make_entry()
    with pytest.raises(PermissionError):
        entry.save()
    with pytest.raises(PermissionError):
        entry.delete()
    with pytest.raises(PermissionError):
        AuditLog.objects.all().update(reason="x")
    with pytest.raises(PermissionError):
        AuditLog.objects.all().delete()


def test_database_trigger_refuses_update_and_recent_delete():
    entry = make_entry()
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("UPDATE audit_auditlog SET reason = 'falsifié' WHERE id = %s", [entry.pk])
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("DELETE FROM audit_auditlog WHERE id = %s", [entry.pk])


def test_database_allows_purge_after_one_year_only():
    recent = make_entry()
    old_at = timezone.now() - dt.timedelta(days=400)
    with connection.cursor() as cursor:
        # L'INSERT est permis : on crée directement une entrée datée de plus d'un an.
        cursor.execute(
            "INSERT INTO audit_auditlog (at, action, target_type, target_id, target_repr, reason, workstation)"
            " VALUES (%s, 'PAYMENT', 'orders.Order', '1', '#001', '', '') RETURNING id",
            [old_at],
        )
        old_id = cursor.fetchone()[0]
        cursor.execute("DELETE FROM audit_auditlog WHERE at < now() - interval '1 year'")
    assert not AuditLog.objects.filter(pk=old_id).exists()
    assert AuditLog.objects.filter(pk=recent.pk).exists()
