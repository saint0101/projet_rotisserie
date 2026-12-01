"""Justificatifs : liste « reçus à émettre », RNE/FNE, WhatsApp, lien public et PDF (T-43 à T-45)."""

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.accounts.permissions import permission_required
from apps.core.layout import layout_context

from . import services
from .models import Receipt


def _public_link(request: HttpRequest, receipt: Receipt) -> str:
    return request.build_absolute_uri(services.public_path(receipt))


@permission_required("receipts.send")
def receipt_list(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    """Onglets « À émettre » (sans numéro RNE/FNE, EF-33) et « Émis » du jour."""
    tab = request.GET.get("onglet", "a-emettre")
    pending = Receipt.objects.with_order().pending_fiscal().order_by("issued_at")
    issued = (
        Receipt.objects.with_order()
        .with_fiscal()
        .filter(fiscal_recorded_at__date=timezone.localdate())
        .order_by("-fiscal_recorded_at")
    )
    selected = None
    if pk is not None:
        selected = get_object_or_404(Receipt.objects.with_order(), pk=pk)
        tab = "emis" if selected.fiscal_number else "a-emettre"
    elif tab == "a-emettre":
        selected = pending.first()
    return render(
        request,
        "receipts/list.html",
        {
            "tab": tab,
            "pending": pending,
            "issued": issued,
            "items": pending if tab == "a-emettre" else issued,
            "selected": selected,
            "public_link": _public_link(request, selected) if selected else "",
            "fiscal_types": Receipt.FiscalType.choices,
            **layout_context(request, nav_active="recus"),
        },
    )


@require_POST
@permission_required("receipts.send")
def fiscal(request: HttpRequest, pk: int) -> HttpResponse:
    try:
        receipt = services.record_fiscal(
            pk,
            request.user,
            fiscal_type=request.POST.get("fiscal_type", "FNE"),
            fiscal_number=request.POST.get("fiscal_number", ""),
            request=request,
        )
    except services.ReceiptError as exc:
        messages.error(request, str(exc))
        return redirect("receipts:detail", pk=pk)
    messages.success(request, f"Justificatif {receipt.display_number} : {receipt.fiscal_number}.")
    if request.POST.get("next") == "order":
        return redirect("orders:detail", pk=receipt.order_id)
    return redirect("receipts:list")


@permission_required("receipts.send")
def whatsapp(request: HttpRequest, pk: int) -> HttpResponse:
    """Note la date d'envoi puis ouvre WhatsApp avec le message prérempli (EF-34)."""
    receipt = get_object_or_404(Receipt.objects.with_order(), pk=pk)
    url = services.whatsapp_url(receipt, _public_link(request, receipt))
    if url is None:
        messages.error(request, "Pas de numéro client pour cette commande.")
        return redirect("receipts:detail", pk=pk)
    services.mark_whatsapp_sent(receipt)
    return redirect(url)


@require_POST
@permission_required("receipts.send")
def issue(request: HttpRequest, order_pk: int) -> HttpResponse:
    receipt = services.ensure_receipt(order_pk)
    if receipt is None:
        messages.error(
            request, "Encaissez d'abord la commande : le justificatif atteste un paiement."
        )
        return redirect("orders:detail", pk=order_pk)
    return redirect("receipts:detail", pk=receipt.pk)


# ------------------------------------------------------------------ lien public (sans connexion)
def _by_token(token: str) -> Receipt:
    receipt = Receipt.objects.filter(token=token).first()
    if receipt is None:
        raise Http404("Justificatif introuvable.")
    return receipt


@never_cache
def public_receipt(request: HttpRequest, token: str) -> HttpResponse:
    receipt = _by_token(token)
    if receipt.is_expired:
        return render(request, "receipts/expired.html", {"receipt": receipt}, status=410)
    return render(request, "receipts/public.html", {"receipt": receipt, "c": receipt.content})


@never_cache
def public_pdf(request: HttpRequest, token: str) -> HttpResponse:
    receipt = _by_token(token)
    if receipt.is_expired:
        return render(request, "receipts/expired.html", {"receipt": receipt}, status=410)
    try:
        pdf = services.render_pdf(receipt)
    except services.PdfUnavailable:  # pragma: no cover - dépend du système
        raise Http404("PDF indisponible sur ce serveur.") from None
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'inline; filename="justificatif-{receipt.display_number}.pdf"'
    )
    return response
