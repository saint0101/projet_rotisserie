"""Outils communs pour l'administration Django."""

from django.contrib import admin
from django.http import HttpRequest


class ReadOnlyAdminMixin:
    """Consultation seule : ni ajout, ni modification, ni suppression (audit, historiques)."""

    def has_add_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj=None) -> bool:
        return False


class ReadOnlyTabularInline(ReadOnlyAdminMixin, admin.TabularInline):
    extra = 0
    can_delete = False
