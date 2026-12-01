"""Application livreur (préfixe /livreur/) et affectation depuis le poste (T-32 à T-36)."""

from django.urls import path

from . import views

app_name = "delivery"
urlpatterns = [
    path("", views.home, name="home"),
    path("courses/", views.runs, name="runs"),
    path("courses/<int:pk>/", views.run_detail, name="run"),
    path("courses/<int:pk>/partir/", views.depart, name="depart"),
    path("courses/<int:pk>/livrer/", views.deliver, name="deliver"),
    path("courses/<int:pk>/echec/", views.fail, name="fail"),
    path("partir/", views.depart_all, name="depart_all"),
    path("caisse/", views.my_cash, name="cash"),
    path("caisse/cloturer/", views.close_cash, name="close_cash"),
    # Poste opérateur : mode de livraison et livreur (EF-21)
    path("affecter/<int:pk>/", views.assign, name="assign"),
]
