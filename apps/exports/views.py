"""Écran Exports du gérant (T-07) : 1 clic par jeu de données, CSV ou Excel."""

from django.http import Http404, HttpRequest, HttpResponse
from django.http.response import HttpResponseBase
from django.shortcuts import render

from apps.accounts.permissions import permission_required
from apps.audit.models import AuditAction, AuditLog
from apps.audit.services import record

from . import services


@permission_required("exports.run")
def index(request: HttpRequest) -> HttpResponse:
    p = services.period(request.GET.get("periode", "jour"))
    history = AuditLog.objects.filter(action=AuditAction.EXPORT).select_related("actor")[:10]
    return render(
        request,
        "exports/index.html",
        {
            "datasets": services.DATASETS.values(),
            "period": p,
            "periods": services.PERIOD_CHOICES,
            "history": history,
            "nav_active": "exports",
        },
    )


@permission_required("exports.run")
def download(request: HttpRequest, dataset: str, fmt: str) -> HttpResponseBase:
    if dataset not in services.DATASETS or fmt not in ("csv", "xlsx"):
        raise Http404
    ds = services.DATASETS[dataset]
    p = services.period(request.GET.get("periode", "jour"))
    label = f"{ds.title} · {'Excel' if fmt == 'xlsx' else 'CSV'}" + (
        f" · {p.label}" if ds.uses_period else ""
    )
    record(
        request.user,
        AuditAction.EXPORT,
        target_label=label,
        reason="Export de données",
        request=request,
    )
    return services.xlsx_response(ds, p) if fmt == "xlsx" else services.csv_response(ds, p)
