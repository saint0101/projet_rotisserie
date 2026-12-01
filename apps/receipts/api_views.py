"""API justificatifs : liste « reçus à émettre » et rattachement RNE/FNE (EF-33)."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasRolePermission

from . import services
from .models import Receipt
from .serializers import FiscalInputSerializer, ReceiptSerializer


class PendingView(APIView):
    """GET /api/v1/receipts/pending/ : justificatifs sans numéro RNE/FNE."""

    permission_classes = [HasRolePermission]
    required_permission = "receipts.send"

    @extend_schema(responses=ReceiptSerializer(many=True))
    def get(self, request: Request) -> Response:
        receipts = Receipt.objects.with_order().pending_fiscal().order_by("issued_at")
        return Response(ReceiptSerializer(receipts, many=True).data)


class FiscalView(APIView):
    """POST /api/v1/receipts/<id>/fiscal/ : rattache le numéro RNE/FNE."""

    permission_classes = [HasRolePermission]
    required_permission = "receipts.send"

    @extend_schema(request=FiscalInputSerializer, responses=ReceiptSerializer)
    def post(self, request: Request, pk: int) -> Response:
        serializer = FiscalInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            receipt = services.record_fiscal(
                pk, request.user, request=request, **serializer.validated_data
            )
        except services.ReceiptError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ReceiptSerializer(receipt).data)
