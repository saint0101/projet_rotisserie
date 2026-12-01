"""Routes de l'API REST des commandes (incluses dans config/api_urls.py)."""

from rest_framework.routers import SimpleRouter

from . import api_views

router = SimpleRouter()
router.register("", api_views.OrderViewSet, basename="order")
urlpatterns = router.urls
