"""Écran Journal d'audit du gérant (T-06) : consultation filtrée, export CSV de la sélection."""

import csv
import datetime as dt

from django.core.paginator import Paginator
from django.db.models import Q, QuerySet
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.permissions import permission_required
from apps.exports.services import csv_safe

from .models import AuditAction, AuditLog

PERIODS = [
    ("jour", "Aujourd'hui"),
    ("2j", "Hier et aujourd'hui"),
    ("7j", "7 derniers jours"),
    ("30j", "30 derniers jours"),
    ("tout", "Tout (1 an)"),
]
PERIOD_DAYS = {"jour": 0, "2j": 1, "7j": 6, "30j": 29}


def filtered_entries(params: dict) -> QuerySet[AuditLog]:
    qs = AuditLog.objects.select_related("actor")
    if q := params.get("q", "").strip():
        qs = qs.filter(Q(target_repr__icontains=q) | Q(reason__icontains=q) | Q(target_id=q))
    if action := params.get("action"):
        qs = qs.filter(action=action)
    if actor := params.get("auteur"):
        qs = qs.filter(actor_id=actor)
    days = PERIOD_DAYS.get(params.get("periode", "7j"))
    if days is not None:
        start = timezone.localdate() - dt.timedelta(days=days)
        qs = qs.filter(at__date__gte=start)
    return qs


@permission_required("audit.view")
def entry_list(request: HttpRequest) -> HttpResponse:
    params = {k: request.GET.get(k, "") for k in ("q", "action", "auteur", "periode")}
    params["periode"] = params["periode"] or "7j"
    qs = filtered_entries(params)
    if request.GET.get("format") == "csv":
        return _csv(qs)
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    actors = User.objects.filter(pk__in=AuditLog.objects.values("actor")).order_by("first_name")
    query = request.GET.copy()
    query.pop("page", None)
    return render(
        request,
        "audit/list.html",
        {
            "page": page,
            "params": params,
            "actions": AuditAction.choices,
            "actors": actors,
            "periods": PERIODS,
            "querystring": query.urlencode(),
            "nav_active": "audit",
        },
    )


def _csv(qs: QuerySet[AuditLog]) -> HttpResponse:
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="journal-audit_{timezone.localdate().isoformat()}.csv"'
    )
    response.write("﻿")
    writer = csv.writer(response)
    writer.writerow(["Date", "Auteur", "Action", "Objet", "Avant", "Après", "Motif", "Poste", "IP"])
    for e in qs.iterator(chunk_size=500):
        row = [
            timezone.localtime(e.at).strftime("%Y-%m-%d %H:%M:%S"),
            e.actor.get_full_name() if e.actor else "système",
            e.get_action_display(),
            e.target_repr,
            e.before or "",
            e.after or "",
            e.reason,
            e.workstation,
            e.ip_address or "",
        ]
        # Objet, motif, avant/après reprennent des saisies (noms, notes) : pas de formules.
        writer.writerow([csv_safe(value) for value in row])
    return response
