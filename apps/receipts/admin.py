from django.contrib import admin

from .models import Receipt


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = ("display_number", "order", "issued_at", "fiscal_type", "fiscal_number")
    search_fields = ("fiscal_number",)
    readonly_fields = ("order", "year", "number", "issued_at", "token", "content")

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
