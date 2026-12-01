"""Serializers DRF des commandes : validation de forme de la saisie (écran et API)."""

from rest_framework import serializers

from apps.payments.models import PaymentMethod

from .models import Fulfillment, Order, OrderLine, OrderStatus
from .pricing import DiscountKind


class LineInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=99)
    option_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), required=False, default=list
    )
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class DiscountInputSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=[(k.value, k.value) for k in DiscountKind])
    value = serializers.IntegerField(min_value=0)
    reason_id = serializers.IntegerField(required=False, allow_null=True)
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class OrderInputSerializer(serializers.Serializer):
    client_uuid = serializers.UUIDField(
        required=False, allow_null=True, help_text="Clé d'idempotence (T-24)."
    )
    channel = serializers.CharField(max_length=30)
    fulfillment = serializers.ChoiceField(
        choices=Fulfillment.choices, required=False, default=Fulfillment.LIVRAISON
    )
    customer_id = serializers.IntegerField(required=False, allow_null=True)
    customer_name = serializers.CharField(
        max_length=120,
        required=False,
        allow_blank=True,
        default="",
        help_text="Comptoir / plateforme : prénom ou n° de bip (facultatif).",
    )
    address_id = serializers.IntegerField(required=False, allow_null=True)
    platform_reference = serializers.CharField(
        max_length=60, required=False, allow_blank=True, default=""
    )
    platform_time = serializers.TimeField(
        required=False, allow_null=True, input_formats=["%H:%M", "%H:%M:%S"]
    )
    lines = LineInputSerializer(many=True)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    discount = DiscountInputSerializer(required=False, allow_null=True)
    manager_pin = serializers.CharField(
        max_length=4, required=False, allow_blank=True, default="", write_only=True
    )
    payment_method = serializers.ChoiceField(
        choices=[("", ""), *PaymentMethod.choices], required=False, default=""
    )
    entry_seconds = serializers.IntegerField(
        min_value=0,
        required=False,
        default=0,
        help_text="Durée de saisie mesurée par l'écran (KPI-09).",
    )


class ReentryInputSerializer(OrderInputSerializer):
    """Bon papier ressaisi après une panne (EF-57)."""

    declared_time = serializers.TimeField(
        input_formats=["%H:%M", "%H:%M:%S"], help_text="Heure écrite sur le bon."
    )
    served = serializers.ChoiceField(
        choices=[("1", "Déjà servi"), ("0", "À préparer")],
        error_messages={"required": "Indiquez si le bon a déjà été servi."},
    )
    payment_reference = serializers.CharField(
        max_length=60, required=False, allow_blank=True, default=""
    )


class OrderUpdateSerializer(OrderInputSerializer):
    channel = serializers.CharField(max_length=30, required=False, default="")
    reason = serializers.CharField(max_length=200)


class OrderLineSerializer(serializers.ModelSerializer):
    options: serializers.SlugRelatedField = serializers.SlugRelatedField(
        many=True, read_only=True, slug_field="option_name"
    )

    class Meta:
        model = OrderLine
        fields = (
            "product_id",
            "product_name",
            "quantity",
            "unit_price",
            "options_unit_total",
            "line_total",
            "options",
            "note",
        )


class OrderSerializer(serializers.ModelSerializer):
    number = serializers.CharField(source="short_number", read_only=True)
    channel = serializers.CharField(source="channel.code", read_only=True)
    status_display = serializers.CharField(read_only=True)
    lines = OrderLineSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = (
            "id",
            "public_id",
            "number",
            "service_date",
            "channel",
            "fulfillment",
            "status",
            "status_display",
            "customer_id",
            "customer_name",
            "customer_phone",
            "delivery_neighborhood",
            "delivery_landmark",
            "items_total",
            "delivery_fee",
            "delivery_fee_waived",
            "discount_amount",
            "total",
            "payment_method",
            "payment_status",
            "platform_reference",
            "estimated_minutes",
            "note",
            "lines",
            "opened_at",
            "validated_at",
            "prep_started_at",
            "ready_at",
            "departed_at",
            "delivered_at",
            "cancelled_at",
        )
        read_only_fields = fields


class TransitionInputSerializer(serializers.Serializer):
    to = serializers.ChoiceField(choices=OrderStatus.choices)
    reason_id = serializers.IntegerField(required=False, allow_null=True)
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    manager_pin = serializers.CharField(
        max_length=4, required=False, allow_blank=True, default="", write_only=True
    )
