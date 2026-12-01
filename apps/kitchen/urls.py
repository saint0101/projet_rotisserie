"""Routes de l'écran de production (préfixe /cuisine/)."""

from django.urls import path

from . import views

app_name = "kitchen"
urlpatterns = [
    path("", views.home, name="home"),
    path("file/", views.queue, name="queue"),
    path("commandes/<int:pk>/avancer/", views.advance, name="advance"),
    path("commandes/<int:pk>/ticket/", views.ticket, name="ticket"),
]
