from django.contrib import admin

from .models import Outage


@admin.register(Outage)
class OutageAdmin(admin.ModelAdmin):
    list_display = ("started_at", "ended_at", "cause", "reported_by")
