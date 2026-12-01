"""Routes des clients (préfixe /clients/)."""

from django.urls import path

from . import views

app_name = "customers"
urlpatterns = [
    path("", views.customer_list, name="list"),
    path("recherche/", views.lookup, name="lookup"),
    path("nouveau/", views.quick_create, name="quick_create"),
    path("<int:pk>/", views.customer_detail, name="detail"),
    path("<int:pk>/modifier/", views.customer_edit, name="edit"),
    path("<int:pk>/telephones/", views.phone_add, name="phone_add"),
    path("<int:pk>/telephones/<int:phone_pk>/", views.phone_action, name="phone_action"),
    path("<int:pk>/adresses/nouvelle/", views.address_form, name="address_create"),
    path("<int:pk>/adresses/<int:address_pk>/", views.address_form, name="address_edit"),
    path("<int:pk>/consentement/", views.consent, name="consent"),
    path("<int:pk>/donnees/", views.export_data, name="export_data"),
    path("<int:pk>/anonymiser/", views.anonymize, name="anonymize"),
]
