"""Serializers DRF des clients."""

from rest_framework import serializers

from .models import Address, Customer


class AddressSerializer(serializers.ModelSerializer):
    neighborhood = serializers.CharField(source="neighborhood.name", default="", read_only=True)
    zone = serializers.CharField(source="zone.name", default="", read_only=True)
    zone_fee = serializers.IntegerField(source="zone.fee", default=None, read_only=True)

    class Meta:
        model = Address
        fields = (
            "id",
            "label",
            "neighborhood",
            "details",
            "zone",
            "zone_fee",
            "landmark",
            "is_default",
        )


class CustomerSerializer(serializers.ModelSerializer):
    phones: serializers.SlugRelatedField = serializers.SlugRelatedField(
        many=True, read_only=True, slug_field="number"
    )
    addresses = AddressSerializer(many=True, read_only=True)

    class Meta:
        model = Customer
        fields = (
            "id",
            "name",
            "phones",
            "addresses",
            "marketing_consent",
            "marketing_consent_at",
            "last_order_at",
        )


class QuickCreateSerializer(serializers.Serializer):
    phone = serializers.CharField()
    name = serializers.CharField(max_length=120)
    neighborhood = serializers.CharField(max_length=80)
    zone = serializers.IntegerField(
        required=False, allow_null=True, help_text="Id de zone si le quartier est inconnu."
    )
    landmark = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class ReorderLineSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    product_name = serializers.CharField()
    quantity = serializers.IntegerField()
    option_ids = serializers.ListField(child=serializers.IntegerField())
    note = serializers.CharField(allow_blank=True)
    is_available = serializers.BooleanField()
    unavailable_reason = serializers.CharField(allow_blank=True)
