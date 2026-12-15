"""API REST des commandes : la même logique que l'écran de saisie (services et machine à états)."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.permissions import HasRolePermission, has_perm
from apps.accounts.services import TooManyAttempts, check_manager_pin
from apps.settings_app.models import Reason

from . import services, transitions
from .models import Order
from .serializers import OrderInputSerializer, OrderSerializer, TransitionInputSerializer


class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """/api/v1/orders/ : commandes du jour (filtre ?status=), création, aperçu, changement de statut."""

    serializer_class = OrderSerializer
    permission_classes = [HasRolePermission]
    required_permission = "zone.operateur"

    def get_permissions(self):
        self.required_permission = {"create": "orders.create", "preview": "orders.create"}.get(
            self.action or "", "zone.operateur"
        )
        if self.action in ("list", "retrieve", "transition") and has_perm(
            self.request.user, "zone.cuisine"
        ):
            self.required_permission = "zone.cuisine"
        if self.action == "transition" and has_perm(self.request.user, "delivery.run"):
            self.required_permission = "delivery.run"
        return super().get_permissions()

    def get_queryset(self):
        qs = (
            Order.objects.with_details()
            .filter(service_date=timezone.localdate())
            .order_by("validated_at")
        )
        if status_filter := self.request.query_params.get("status"):
            qs = qs.filter(status__in=status_filter.split(","))
        return qs

    @extend_schema(
        parameters=[OpenApiParameter("status", str, description="Statuts séparés par des virgules")]
    )
    def list(self, request: Request, *args, **kwargs) -> Response:
        return super().list(request, *args, **kwargs)

    @extend_schema(
        request=OrderInputSerializer, responses={201: OrderSerializer, 200: OrderSerializer}
    )
    def create(self, request: Request) -> Response:
        """Valide et envoie en cuisine. Idempotent : même client_uuid → même commande (200)."""
        serializer = OrderInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            order, created = services.create_order(
                request.user, serializer.validated_data, request=request
            )
        except services.OrderInputError as exc:
            return Response(
                {"detail": exc.message, "field": exc.field}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response(
            OrderSerializer(order).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @extend_schema(request=OrderInputSerializer, responses={200: dict})
    @action(detail=False, methods=["post"])
    def preview(self, request: Request) -> Response:
        """Montants, délai et avertissements, sans rien enregistrer."""
        serializer = OrderInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            pv = services.preview(request.user, serializer.validated_data)
        except services.OrderInputError as exc:
            return Response(
                {"detail": exc.message, "field": exc.field}, status=status.HTTP_400_BAD_REQUEST
            )
        t = pv.totals
        return Response(
            {
                "items_total": t.items_total,
                "delivery_fee": t.delivery_fee,
                "delivery_fee_waived": t.delivery_fee_waived,
                "discount_amount": t.discount_amount,
                "total": t.total,
                "estimated_minutes": pv.estimated_minutes,
                "discount_needs_manager": pv.discount_needs_manager,
                "warnings": pv.warnings,
            }
        )

    @extend_schema(request=TransitionInputSerializer, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    def transition(self, request: Request, pk: int) -> Response:
        """Change le statut via la machine à états (droits, motif, code du gérant)."""
        serializer = TransitionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        get_object_or_404(Order, pk=pk)
        try:
            manager = (
                check_manager_pin(data["manager_pin"], actor=request.user, request=request)
                if data.get("manager_pin")
                else None
            )
        except TooManyAttempts as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        reason = Reason.objects.filter(pk=data.get("reason_id") or 0).first()
        try:
            order = transitions.apply(
                pk,
                data["to"],
                request.user,
                reason=reason,
                note=data["note"],
                manager=manager,
                request=request,
            )
        except transitions.TransitionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(OrderSerializer(Order.objects.with_details().get(pk=order.pk)).data)
