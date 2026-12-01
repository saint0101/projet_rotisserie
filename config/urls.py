"""Routes du projet : chaque app Django branche ici ses écrans HTML (urls.py)
et son API REST (api_urls.py, regroupées dans config/api_urls.py sous /api/v1/)."""

from django.conf import settings
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path
from django_otp.admin import OTPAdminSite

if settings.ADMIN_REQUIRES_OTP:
    # L'admin technique exige aussi la double authentification (T-08).
    admin.site.__class__ = OTPAdminSite

admin.site.site_header = "Tasty Roasty · administration technique"
admin.site.site_title = "Tasty Roasty"

urlpatterns: list[URLPattern | URLResolver] = [
    path("", include("apps.core.urls")),
    path("", include("apps.accounts.urls")),
    # Espaces par rôle (matrice : apps/accounts/permissions.py)
    path("operateur/", include("apps.orders.urls")),
    path("cuisine/", include("apps.kitchen.urls")),
    path("livreur/", include("apps.delivery.urls")),
    path("caisses/", include("apps.delivery.cash_urls")),
    path("paiements/", include("apps.payments.urls")),
    path("ressaisie/", include("apps.continuity.urls")),
    path("recus/", include("apps.receipts.urls")),
    path("r/", include("apps.receipts.public_urls")),  # lien du justificatif envoyé au client
    path("gerant/", include("apps.dashboard.urls")),
    path("gerant/parametres/", include("apps.settings_app.urls")),
    path("gerant/journal/", include("apps.audit.urls")),
    path("gerant/exports/", include("apps.exports.urls")),
    path("catalogue/", include("apps.catalog.urls")),
    path("clients/", include("apps.customers.urls")),
    path("admin/", admin.site.urls),
    path("api/v1/", include("config.api_urls")),
]

if settings.DEBUG:
    from django.conf.urls.static import static

    # Photos du catalogue en dev ; en prod, Nginx sert /media/.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

if settings.API_DOCS_ENABLED:
    from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
        path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    ]
