"""API REST du catalogue : grille au prix du canal, produit épuisé."""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasRolePermission
from apps.settings_app.models import Channel

from . import services
from .models import Product
from .serializers import AvailabilitySerializer, MenuItemSerializer


class MenuView(APIView):
    """GET /api/v1/catalog/menu/?channel=GLOVO : produits vendables au prix du canal (RG-04)."""

    permission_classes = [HasRolePermission]
    required_permission = "orders.create"

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "channel", str, description="Code du canal (TELEPHONE, GLOVO…)", required=True
            )
        ],
        responses=MenuItemSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        channel = get_object_or_404(
            Channel, code=request.query_params.get("channel", ""), is_active=True
        )
        return Response(MenuItemSerializer(services.menu_for_channel(channel), many=True).data)


class AvailabilityView(APIView):
    """POST /api/v1/catalog/products/<id>/availability/ {"is_available": false} : épuisé en 1 clic (EF-14)."""

    permission_classes = [HasRolePermission]
    required_permission = "catalog.sold_out"
    serializer_class = AvailabilitySerializer

    @extend_schema(request=AvailabilitySerializer, responses=AvailabilitySerializer)
    def post(self, request: Request, pk: int) -> Response:
        serializer = AvailabilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = get_object_or_404(Product, pk=pk, is_active=True)
        services.set_availability(
            request.user, product, serializer.validated_data["is_available"], request=request
        )
        return Response({"is_available": product.is_available})
