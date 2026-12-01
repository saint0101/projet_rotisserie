import datetime as dt

from django.utils import timezone

from apps.core.utils import format_fcfa, normalize_phone, service_date


def test_format_fcfa_uses_thin_spaces_and_no_decimals():
    assert format_fcfa(12500) == "12 500 F CFA"
    assert format_fcfa(0) == "0 F CFA"


def test_normalize_phone_strips_country_code_and_separators():
    assert normalize_phone("07 07 12 34 56") == "0707123456"
    assert normalize_phone("+225 07 07 12 34 56") == "0707123456"
    assert normalize_phone("00225 0707123456") == "0707123456"


def test_service_date_is_abidjan_local_date():
    moment = dt.datetime(2026, 12, 11, 23, 30, tzinfo=dt.UTC)  # Abidjan = UTC+0
    assert service_date(moment) == dt.date(2026, 12, 11)
    assert service_date() == timezone.localdate()
