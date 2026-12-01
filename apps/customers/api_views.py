"""API REST des clients : recherche par téléphone, création rapide, « même commande »."""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasRolePermission
from apps.settings_app.models import DeliveryZone

from . import services
from .models import Customer
from .serializers import CustomerSerializer, QuickCreateSerializer, ReorderLineSerializer


class LookupView(APIView):
    """GET /api/v1/customers/lookup/?phone=0707123456 : fiche (200) ou 404 (EF-03)."""

    permission_classes = [HasRolePermission]
    required_permission = "customers.manage"

    @extend_schema(
        parameters=[OpenApiParameter("phone", str, required=True)], responses=CustomerSerializer
    )
    def get(self, request: Request) -> Response:
        customer = services.find_by_phone(request.query_params.get("phone", ""))
        if customer is None:
            return Response({"detail": "Client inconnu."}, status=status.HTTP_404_NOT_FOUND)
        return Response(CustomerSerializer(customer).data)


class QuickCreateView(APIView):
    """POST /api/v1/customers/ : création rapide (nom + quartier)."""

    permission_classes = [HasRolePermission]
    required_permission = "customers.manage"
    serializer_class = QuickCreateSerializer

    @extend_schema(request=QuickCreateSerializer, responses={201: CustomerSerializer})
    def post(self, request: Request) -> Response:
        serializer = QuickCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        zone_id = data.pop("zone", None)
        zone = get_object_or_404(DeliveryZone, pk=zone_id) if zone_id else None
        try:
            customer = services.quick_create(request.user, zone=zone, request=request, **data)
        except services.CustomerError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            CustomerSerializer(services.find_by_phone(customer.primary_phone)).data, status=201
        )


class ReorderView(APIView):
    """GET /api/v1/customers/<id>/reorder/ : lignes de la dernière commande (EF-04, T-15)."""

    permission_classes = [HasRolePermission]
    required_permission = "orders.create"

    @extend_schema(responses=ReorderLineSerializer(many=True))
    def get(self, request: Request, pk: int) -> Response:
        customer = get_object_or_404(Customer, pk=pk, is_anonymized=False)
        return Response(ReorderLineSerializer(services.reorder_lines(customer), many=True).data)
