import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_openapi_schema_is_served_in_test_env(client):
    response = client.get(reverse("api-schema"))
    assert response.status_code == 200
    assert b"Tasty Roasty" in response.content


def test_api_requires_authentication_by_default(settings):
    assert (
        "rest_framework.permissions.IsAuthenticated"
        in (settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"])
    )
