"""Routes : connexion de l'équipe et du gérant, poste, gestion des utilisateurs."""

from django.urls import path

from . import views

app_name = "accounts"
urlpatterns = [
    path("connexion/", views.login_picker, name="login"),
    path("connexion/pin/<str:username>/", views.pin_login, name="pin_login"),
    path("connexion/nouveau-code/", views.change_pin, name="change_pin"),
    path("connexion/gerant/", views.manager_login, name="manager_login"),
    path("connexion/verification/", views.otp_verify, name="otp_verify"),
    path("connexion/double-authentification/", views.otp_setup, name="otp_setup"),
    path("connexion/poste/", views.choose_workstation, name="workstation"),
    path("deconnexion/", views.logout_view, name="logout"),
    path("gerant/utilisateurs/", views.user_list, name="user_list"),
    path("gerant/utilisateurs/nouveau/", views.user_create, name="user_create"),
    path("gerant/utilisateurs/<int:pk>/", views.user_edit, name="user_edit"),
    path("gerant/utilisateurs/<int:pk>/code/", views.user_reset_pin, name="user_reset_pin"),
    path("gerant/utilisateurs/<int:pk>/deverrouiller/", views.user_unlock, name="user_unlock"),
    path(
        "gerant/utilisateurs/<int:pk>/activation/",
        views.user_toggle_active,
        name="user_toggle_active",
    ),
]
