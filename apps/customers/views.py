"""Écrans clients : liste, fiche, recherche par téléphone (HTMX), création rapide."""

import json

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.permissions import permission_required
from apps.core.layout import layout_context
from apps.core.utils import normalize_phone
from apps.orders.models import OrderStatus
from apps.settings_app.models import Neighborhood

from . import services
from .forms import AddressForm, CustomerForm, PhoneForm, QuickCustomerForm
from .models import Address, Customer, CustomerPhone

FILTERS = [
    ("tous", "Tous"),
    ("fideles", f"Fidèles ({services.LOYAL_ORDER_COUNT}+)"),
    ("sans-consentement", "Sans consentement"),
]


@permission_required("customers.manage")
def customer_list(request: HttpRequest) -> HttpResponse:
    qs = (
        Customer.objects.filter(is_anonymized=False)
        .annotate(
            order_count=Count(
                "orders", filter=~Q(orders__status__in=[OrderStatus.BROUILLON, OrderStatus.ANNULEE])
            )
        )
        .prefetch_related("phones")
        .order_by("-last_order_at", "name")
    )
    if q := request.GET.get("q", "").strip():
        digits = normalize_phone(q)
        qs = qs.filter(
            Q(name__icontains=q)
            | (Q(phones__number__startswith=digits) if digits else Q(pk__in=[]))
        ).distinct()
    current = request.GET.get("filtre", "tous")
    if current == "fideles":
        qs = qs.filter(order_count__gte=services.LOYAL_ORDER_COUNT)
    elif current == "sans-consentement":
        qs = qs.filter(marketing_consent=False)
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(
        request,
        "customers/list.html",
        {
            "page": page,
            "q": q,
            "filters": FILTERS,
            "current": current,
            **layout_context(request, nav_active="clients"),
        },
    )


@permission_required("customers.manage")
def customer_detail(request: HttpRequest, pk: int) -> HttpResponse:
    customer = get_object_or_404(
        Customer.objects.prefetch_related("phones", "addresses__neighborhood", "addresses__zone"),
        pk=pk,
    )
    orders = customer.orders.select_related("channel").order_by("-service_date", "-daily_number")[
        :20
    ]
    return render(
        request,
        "customers/detail.html",
        {
            "customer": customer,
            "stats": services.stats(customer),
            "orders": orders,
            "form": CustomerForm(instance=customer),
            "phone_form": PhoneForm(),
            "last_order": services.last_order(customer),
            **layout_context(request, nav_active="clients"),
        },
    )


@require_POST
@permission_required("customers.manage")
def customer_edit(request: HttpRequest, pk: int) -> HttpResponse:
    customer = get_object_or_404(Customer, pk=pk)
    form = CustomerForm(request.POST, instance=Customer.objects.get(pk=pk))
    if form.is_valid():
        services.update_customer(request.user, customer, form.cleaned_data, request=request)
        messages.success(request, "Fiche enregistrée.")
    else:
        messages.error(request, "Le nom est obligatoire.")
    return redirect("customers:detail", pk=pk)


# ------------------------------------------------------------- téléphones
@require_POST
@permission_required("customers.manage")
def phone_add(request: HttpRequest, pk: int) -> HttpResponse:
    customer = get_object_or_404(Customer, pk=pk)
    form = PhoneForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Le numéro doit comporter 10 chiffres.")
    else:
        try:
            services.add_phone(request.user, customer, form.cleaned_data["number"], request=request)
            messages.success(request, "Numéro ajouté.")
        except services.CustomerError as exc:
            messages.error(request, str(exc))
    return redirect("customers:detail", pk=pk)


@require_POST
@permission_required("customers.manage")
def phone_action(request: HttpRequest, pk: int, phone_pk: int) -> HttpResponse:
    phone = get_object_or_404(CustomerPhone, pk=phone_pk, customer_id=pk)
    try:
        if request.POST.get("action") == "principal":
            services.set_primary_phone(request.user, phone)
        else:
            services.remove_phone(request.user, phone, request=request)
    except services.CustomerError as exc:
        messages.error(request, str(exc))
    return redirect("customers:detail", pk=pk)


# --------------------------------------------------------------- adresses
@permission_required("customers.manage")
def address_form(request: HttpRequest, pk: int, address_pk: int | None = None) -> HttpResponse:
    customer = get_object_or_404(Customer, pk=pk)
    address = (
        get_object_or_404(Address, pk=address_pk, customer=customer)
        if address_pk
        else Address(customer=customer)
    )
    form = AddressForm(request.POST or None, instance=address)
    if request.method == "POST":
        if request.POST.get("action") == "supprimer" and address.pk:
            services.delete_address(request.user, address, request=request)
            messages.success(request, "Adresse retirée.")
            return redirect("customers:detail", pk=pk)
        if form.is_valid():
            services.save_address(request.user, form.save(commit=False), request=request)
            messages.success(request, "Adresse enregistrée.")
            return redirect("customers:detail", pk=pk)
    return render(
        request,
        "customers/address_form.html",
        {
            "customer": customer,
            "address": address,
            "form": form,
            **layout_context(request, nav_active="clients"),
        },
    )


# ------------------------------------------------------- consentement, RGPD
@require_POST
@permission_required("customers.manage")
def consent(request: HttpRequest, pk: int) -> HttpResponse:
    customer = get_object_or_404(Customer, pk=pk)
    services.set_consent(
        request.user, customer, request.POST.get("consent") == "oui", request=request
    )
    messages.success(request, "Consentement enregistré et daté.")
    return redirect("customers:detail", pk=pk)


@permission_required("customers.privacy")
def export_data(request: HttpRequest, pk: int) -> HttpResponse:
    customer = get_object_or_404(Customer, pk=pk)
    from apps.audit.models import AuditAction
    from apps.audit.services import record

    record(
        request.user,
        AuditAction.EXPORT,
        customer,
        reason="Droit d'accès du client",
        request=request,
    )
    response = HttpResponse(
        json.dumps(services.export_personal_data(customer), ensure_ascii=False, indent=2),
        content_type="application/json; charset=utf-8",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="client-{customer.pk}_{timezone.localdate().isoformat()}.json"'
    )
    return response


@require_POST
@permission_required("customers.privacy")
def anonymize(request: HttpRequest, pk: int) -> HttpResponse:
    customer = get_object_or_404(Customer, pk=pk)
    if request.POST.get("confirm") != "ANONYMISER":
        messages.error(request, "Tapez ANONYMISER pour confirmer.")
        return redirect("customers:detail", pk=pk)
    services.anonymize(request.user, customer, request=request)
    messages.success(
        request,
        "Client anonymisé. Ses commandes restent dans les statistiques, sans données personnelles.",
    )
    return redirect("customers:list")


# ------------------------------------------- recherche par téléphone (T-13)
@permission_required("customers.manage")
def lookup(request: HttpRequest) -> HttpResponse:
    """Composant HTMX de la saisie : suggestions dès 4 chiffres, fiche à 10, création sinon."""
    raw = request.GET.get("tel", "")
    number = normalize_phone(raw)
    context: dict = {"number": number, "raw": raw, "entry": bool(request.GET.get("saisie"))}
    if len(number) == 10:
        customer = services.find_by_phone(number)
        if customer is not None:
            context.update(
                customer=customer,
                stats=services.stats(customer),
                last_order=services.last_order(customer),
                reorder=services.reorder_lines(customer),
            )
        else:
            context.update(
                create_form=QuickCustomerForm(initial={"phone": number}),
                neighborhoods=Neighborhood.objects.values_list("name", flat=True).order_by("name"),
            )
    else:
        context["suggestions"] = services.suggest_by_phone(number)
    if request.htmx:  # type: ignore[attr-defined]
        return render(request, "customers/partials/lookup_result.html", context)
    return render(
        request,
        "customers/lookup.html",
        {**context, **layout_context(request, nav_active="clients")},
    )


@require_POST
@permission_required("customers.manage")
def quick_create(request: HttpRequest) -> HttpResponse:
    form = QuickCustomerForm(request.POST)
    template = "customers/partials/lookup_result.html" if request.htmx else "customers/lookup.html"  # type: ignore[attr-defined]
    if form.is_valid():
        try:
            customer = services.quick_create(request.user, request=request, **form.cleaned_data)
        except services.CustomerError as exc:
            form.add_error(None, str(exc))
        else:
            if not request.htmx:  # type: ignore[attr-defined]
                messages.success(request, f"Client « {customer.name} » créé.")
                return redirect("customers:detail", pk=customer.pk)
            return render(
                request,
                template,
                {
                    "customer": customer,
                    "stats": services.stats(customer),
                    "number": customer.primary_phone,
                    "created": True,
                    "entry": bool(request.POST.get("saisie")),
                },
            )
    return render(
        request,
        template,
        {
            "create_form": form,
            "entry": bool(request.POST.get("saisie")),
            "number": normalize_phone(request.POST.get("phone", "")),
            "neighborhoods": Neighborhood.objects.values_list("name", flat=True).order_by("name"),
            **layout_context(request, nav_active="clients"),
        },
    )
