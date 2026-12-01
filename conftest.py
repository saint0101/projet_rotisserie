"""Fixtures pytest partagées par tous les tests (apps/*/tests et tests/)."""

import pytest

from tests.factories import UserFactory


@pytest.fixture
def operator(db):
    return UserFactory(username="awa", role="OPERATEUR")


@pytest.fixture
def manager(db):
    return UserFactory(username="akissi", first_name="Akissi", last_name="Bamba", role="GERANT")
