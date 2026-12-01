"""Comptes : PIN jamais en clair (T-08), rôles (T-04)."""

import pytest

from apps.accounts.models import Role
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_pin_is_hashed_and_checkable():
    user = UserFactory()
    user.set_pin("1234")
    user.save()
    user.refresh_from_db()

    assert user.has_pin
    assert "1234" not in user.pin_hash
    assert user.pin_hash.startswith(("pbkdf2", "md5", "argon2", "bcrypt", "scrypt"))
    assert user.check_pin("1234")
    assert not user.check_pin("0000")


def test_user_without_pin_never_matches():
    assert not UserFactory().check_pin("")


def test_four_roles_and_manager_flag():
    assert {r.value for r in Role} == {"GERANT", "OPERATEUR", "CUISINE", "LIVREUR"}
    assert UserFactory(role=Role.GERANT).is_manager
    assert not UserFactory(role=Role.LIVREUR).is_manager
