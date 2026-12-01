"""API paiements : confirmation manuelle d'un encaissement (EF-27, EF-28)."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasRolePermission

from . import services
from .serializers import PaymentInputSerializer, PaymentSerializer


class RecordPaymentView(APIView):
    """POST /api/v1/payments/orders/<id>/ : référence unique pour le mobile money (RG-15)."""

    permission_classes = [HasRolePermission]
    required_permission = "payments.record"

    @extend_schema(request=PaymentInputSerializer, responses={201: PaymentSerializer})
    def post(self, request: Request, pk: int) -> Response:
        serializer = PaymentInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            payment = services.record_payment(
                pk,
                request.user,
                method=data["method"],
                reference=data["reference"],
                cash_received=data.get("cash_received"),
                request=request,
            )
        except services.PaymentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)
