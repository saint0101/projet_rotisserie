import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_home_renders_brand_and_env_banner(client):
    response = client.get(reverse("core:home"))

    assert response.status_code == 200
    content = response.content.decode()
    assert "Tasty Roasty" in content
    assert "Application de gestion" in content
    assert "Environnement TEST" in content  # bandeau hors prod
    assert 'lang="fr"' in content


def test_home_does_not_load_assets_from_a_cdn(client):
    content = client.get(reverse("core:home")).content.decode()
    assert "cdn." not in content
    assert "unpkg" not in content


def test_base_template_loads_bootstrap_and_htmx_locally(client):
    content = client.get(reverse("core:home")).content.decode()
    assert "/static/js/bootstrap.bundle.min.js" in content
    assert "/static/js/htmx.min.js" in content
    assert "/static/css/bootstrap.min.css" in content
    assert "/static/css/theme.css" in content
