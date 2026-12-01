"""Serializers DRF du catalogue."""

from rest_framework import serializers


class MenuOptionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    price_delta = serializers.IntegerField()
    is_default = serializers.BooleanField()
    is_available = serializers.BooleanField()


class MenuGroupSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    is_required = serializers.BooleanField()
    max_choices = serializers.IntegerField()
    options = MenuOptionSerializer(many=True)


class MenuItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    short_name = serializers.CharField()
    category = serializers.CharField()
    price = serializers.IntegerField(help_text="Prix du canal demandé, en F CFA.")
    is_available = serializers.BooleanField()
    photo_url = serializers.CharField()
    groups = MenuGroupSerializer(many=True)


class AvailabilitySerializer(serializers.Serializer):
    is_available = serializers.BooleanField()
