"""API REST v1 (Django REST Framework) : /api/v1/<app>/...

Chaque app expose ses routes dans son fichier api_urls.py.
"""

from django.urls import include, path

API_APPS = [
    "accounts",
    "settings_app",
    "audit",
    "catalog",
    "customers",
    "orders",
    "kitchen",
    "delivery",
    "payments",
    "receipts",
    "dashboard",
    "exports",
    "continuity",
]

urlpatterns = [path(f"{app}/", include(f"apps.{app}.api_urls")) for app in API_APPS]
