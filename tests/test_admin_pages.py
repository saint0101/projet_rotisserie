"""Chaque modèle enregistré dans l'admin s'affiche (liste et fiche) sur les données de démo."""

import pytest
from django.contrib import admin
from django.core.management import call_command
from django.urls import reverse

from tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client_with_demo(login_as):
    call_command("seed_demo", verbosity=0)
    superuser = UserFactory(username="root", role="GERANT", is_staff=True, is_superuser=True)
    return login_as(superuser)


def test_admin_requires_two_factor_authentication(login_as):
    superuser = UserFactory(username="root", role="GERANT", is_staff=True, is_superuser=True)
    client = login_as(superuser, otp=False)
    response = client.get(reverse("admin:index"))
    assert response.status_code == 302
    assert "login" in response["Location"]


def test_every_admin_changelist_and_change_page_renders(admin_client_with_demo):
    for model in admin.site._registry:
        opts = model._meta
        url = reverse(f"admin:{opts.app_label}_{opts.model_name}_changelist")
        response = admin_client_with_demo.get(url)
        assert response.status_code == 200, url

        obj = model._default_manager.first()
        if obj is not None:
            url = reverse(f"admin:{opts.app_label}_{opts.model_name}_change", args=[obj.pk])
            assert admin_client_with_demo.get(url).status_code == 200, url
