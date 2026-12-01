"""Sérialiseurs de l'API paiements (T-38, T-39)."""

from rest_framework import serializers

from .models import Payment, PaymentMethod


class PaymentInputSerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=PaymentMethod.choices)
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=60)
    cash_received = serializers.IntegerField(required=False, allow_null=True, min_value=0)


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "order", "method", "amount", "reference", "received_at", "note"]
