"""Routes du poste de commande (préfixe /operateur/)."""

from django.urls import path

from . import views

app_name = "orders"
urlpatterns = [
    path("", views.home, name="home"),
    path("suivi/", views.board, name="board"),
    path("nouvelle/", views.entry, name="entry"),
    path("nouvelle/grille/", views.grid, name="grid"),
    path("nouvelle/apercu/", views.preview, name="preview"),
    path("nouvelle/valider/", views.submit, name="submit"),
    path("commandes/<int:pk>/", views.detail, name="detail"),
    path("commandes/<int:pk>/modifier/", views.edit, name="edit"),
    path("commandes/<int:pk>/modifier/valider/", views.submit_update, name="submit_update"),
    path("commandes/<int:pk>/statut/", views.change_status, name="change_status"),
]
