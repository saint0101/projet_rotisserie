from django.contrib import admin

from apps.core.admin_mixins import ReadOnlyAdminMixin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("order", "method", "amount", "reference", "received_at", "received_by")
    list_filter = ("method",)
    search_fields = ("reference",)
