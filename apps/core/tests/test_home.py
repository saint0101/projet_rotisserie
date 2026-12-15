import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_home_sends_anonymous_visitors_to_login(client):
    response = client.get(reverse("core:home"))
    assert response.status_code == 302
    assert response["Location"] == reverse("accounts:login")


@pytest.mark.parametrize(
    ("role", "target"),
    [
        ("OPERATEUR", "orders:home"),
        ("CUISINE", "kitchen:home"),
        ("LIVREUR", "delivery:home"),
        ("GERANT", "dashboard:home"),
    ],
)
def test_home_sends_each_role_to_its_space(login_as, role, target):
    from tests.factories import UserFactory

    client = login_as(UserFactory(username=f"u-{role}", role=role))
    response = client.get(reverse("core:home"))
    assert response["Location"] == reverse(target)


def test_login_page_renders_brand_and_local_assets(client, terminal):
    content = client.get(reverse("accounts:login")).content.decode()
    assert "Qui êtes-vous ?" in content
    assert "données non réelles" not in content  # pas de bandeau d'environnement
    assert 'lang="fr"' in content
    for asset in (
        "css/bootstrap.min.css",
        "css/theme.css",
        "css/app.css",
        "js/bootstrap.bundle.min.js",
        "js/htmx.min.js",
    ):
        assert f"/static/{asset}" in content
    assert "cdn." not in content
    assert "unpkg" not in content
