"""Routes du projet : chaque app Django branche ici ses écrans HTML (urls.py)
et son API REST (api_urls.py, regroupées dans config/api_urls.py sous /api/v1/)."""

from django.conf import settings
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path

urlpatterns: list[URLPattern | URLResolver] = [
    path("", include("apps.core.urls")),
    path("admin/", admin.site.urls),
    path("api/v1/", include("config.api_urls")),
    # Écrans par rôle, branchés au fil des phases :
    # path("operateur/", include("apps.orders.urls")),
    # path("cuisine/", include("apps.kitchen.urls")),
    # path("livreur/", include("apps.delivery.urls")),
    # path("gerant/", include("apps.dashboard.urls")),
]

if settings.API_DOCS_ENABLED:
    from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
        path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    ]
