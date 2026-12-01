"""Fixtures pytest partagées par tous les tests (apps/*/tests et tests/)."""

import pytest
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice

from tests.factories import UserFactory


@pytest.fixture
def operator(db):
    user = UserFactory(username="awa", role="OPERATEUR")
    user.set_pin("2580")
    user.save()
    return user


@pytest.fixture
def manager(db):
    user = UserFactory(username="akissi", first_name="Akissi", last_name="Bamba", role="GERANT")
    user.set_password("Mot-de-passe-solide-2026")
    user.set_pin("7391")
    user.save()
    return user


@pytest.fixture
def manager_device(manager):
    return TOTPDevice.objects.create(user=manager, name="Test", confirmed=True)


@pytest.fixture
def login_as(client):
    """login_as(user) connecte le client ; pour un gérant, la 2FA est validée (sauf otp=False)."""

    def _login(user, *, otp: bool = True):
        client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
        if user.role == "GERANT" and otp:
            device = TOTPDevice.objects.filter(
                user=user, confirmed=True
            ).first() or TOTPDevice.objects.create(user=user, name="Test", confirmed=True)
            session = client.session
            session[DEVICE_ID_SESSION_KEY] = device.persistent_id
            session.save()
        return client

    return _login
