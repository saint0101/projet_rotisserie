"""Paramètres métier (EF-56)."""

import datetime as dt

import pytest
from django.core.exceptions import ValidationError

from apps.settings_app.models import BusinessSettings, OpeningHours

pytestmark = pytest.mark.django_db


def test_business_settings_is_a_singleton_with_cdc_defaults():
    first = BusinessSettings.load()
    first.free_delivery_threshold = 15000
    first.save()
    with pytest.raises(ValueError, match="existent déjà"):
        BusinessSettings().save()  # une 2e instance n'écrase pas la 1re

    assert BusinessSettings.objects.count() == 1
    s = BusinessSettings.load()
    assert s.kitchen_alert_minutes == 10  # EF-19
    assert s.discount_approval_threshold == 0  # HYPOTHESE Q-24


def test_opening_hours_must_be_ordered():
    hours = OpeningHours(weekday=0, is_open=True, opens_at=dt.time(22), closes_at=dt.time(11))
    with pytest.raises(ValidationError):
        hours.clean()
    OpeningHours(weekday=6, is_open=False).clean()
