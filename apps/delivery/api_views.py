"""API livraison : affectation (poste) et courses du livreur (T-32, T-34)."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasRolePermission

from . import services
from .serializers import AssignInputSerializer, DeliverySerializer, RunSerializer


class AssignView(APIView):
    """POST /api/v1/delivery/orders/<id>/assign/ : mode de livraison et livreur (EF-21)."""

    permission_classes = [HasRolePermission]
    required_permission = "delivery.assign"

    @extend_schema(request=AssignInputSerializer, responses=DeliverySerializer)
    def post(self, request: Request, pk: int) -> Response:
        serializer = AssignInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            delivery = services.assign(
                pk,
                request.user,
                mode=data["mode"],
                courier_id=data.get("courier_id"),
                yango_cost=data.get("yango_cost"),
                request=request,
            )
        except services.DeliveryError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DeliverySerializer(delivery).data)


class MyRunsView(APIView):
    """GET /api/v1/delivery/runs/ : courses du livreur connecté, par étape."""

    permission_classes = [HasRolePermission]
    required_permission = "zone.livreur"

    @extend_schema(responses=dict)
    def get(self, request: Request) -> Response:
        groups = services.runs_for(request.user)
        return Response({k: RunSerializer(v, many=True).data for k, v in groups.items()})
