"""Routes du pilotage (préfixe /gerant/) : en direct, journée, rapprochement (T-48, T-49)."""

from django.urls import path

from . import views

app_name = "dashboard"
urlpatterns = [
    path("", views.home, name="home"),
    path("direct/", views.live_fragment, name="live"),
    path("journee/", views.journee, name="journee"),
    path("rapprochement/", views.rapprochement, name="rapprochement"),
]
