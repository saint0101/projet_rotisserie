from django.contrib import admin

from .models import ChannelStatement


@admin.register(ChannelStatement)
class ChannelStatementAdmin(admin.ModelAdmin):
    list_display = ("channel", "period_start", "period_end", "declared_orders", "declared_amount")
