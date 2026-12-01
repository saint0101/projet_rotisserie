"""Sérialiseurs de l'API justificatifs (T-43, T-44)."""

from rest_framework import serializers

from .models import Receipt


class FiscalInputSerializer(serializers.Serializer):
    fiscal_type = serializers.ChoiceField(choices=Receipt.FiscalType.choices)
    fiscal_number = serializers.CharField(max_length=60)


class ReceiptSerializer(serializers.ModelSerializer):
    display_number = serializers.CharField(read_only=True)
    order_number = serializers.CharField(source="order.short_number", read_only=True)

    class Meta:
        model = Receipt
        fields = [
            "id",
            "display_number",
            "order",
            "order_number",
            "issued_at",
            "fiscal_type",
            "fiscal_number",
            "whatsapp_sent_at",
        ]
