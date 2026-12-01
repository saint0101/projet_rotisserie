"""Routes du catalogue (préfixe /catalogue/)."""

from django.urls import path

from . import views

app_name = "catalog"
urlpatterns = [
    path("", views.product_list, name="list"),
    path("nouveau/", views.product_create, name="product_create"),
    path("<int:pk>/", views.product_edit, name="product_edit"),
    path("<int:pk>/disponibilite/", views.toggle_availability, name="toggle_availability"),
    path("epuises/", views.sold_out_board, name="sold_out"),
    path("epuises/tout-remettre/", views.make_all_available, name="make_all_available"),
    path("options/", views.option_group_list, name="option_groups"),
    path("options/nouveau/", views.option_group_create, name="option_group_create"),
    path("options/<int:pk>/", views.option_group_edit, name="option_group_edit"),
    path("categories/", views.category_list, name="categories"),
]
