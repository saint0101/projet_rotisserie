"""Sérialiseurs de l'API livraison (T-32, T-34)."""

from rest_framework import serializers

from apps.orders.models import Order
from apps.settings_app.models import DeliveryMode

from .models import Delivery


class AssignInputSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=DeliveryMode.choices)
    courier_id = serializers.IntegerField(required=False, allow_null=True)
    yango_cost = serializers.IntegerField(required=False, allow_null=True, min_value=0)


class DeliverySerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.short_number", read_only=True)

    class Meta:
        model = Delivery
        fields = ["order", "order_number", "mode", "courier", "yango_cost", "assigned_at"]


class RunSerializer(serializers.ModelSerializer):
    """Course vue par le livreur : adresse, repère, téléphone, montant (EF-23)."""

    number = serializers.CharField(source="short_number", read_only=True)
    zone = serializers.CharField(source="delivery_zone.name", default="", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "status",
            "customer_name",
            "customer_phone",
            "zone",
            "delivery_neighborhood",
            "delivery_details",
            "delivery_landmark",
            "total",
            "payment_status",
            "note",
        ]
