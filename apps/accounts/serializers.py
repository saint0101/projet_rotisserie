"""Serializers DRF des comptes."""

from rest_framework import serializers

from .models import User
from .permissions import PERMISSIONS, has_perm


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="get_full_name", read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields: tuple[str, ...] = (
            "id",
            "username",
            "full_name",
            "role",
            "role_label",
            "phone",
            "is_active",
        )
        read_only_fields: tuple[str, ...] = fields


class MeSerializer(UserSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta(UserSerializer.Meta):
        fields = (*UserSerializer.Meta.fields, "permissions")
        read_only_fields = fields

    def get_permissions(self, user: User) -> list[str]:
        return sorted(code for code in PERMISSIONS if has_perm(user, code))
