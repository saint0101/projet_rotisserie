"""Écrans du catalogue : gestion (gérant), produits épuisés (cuisine, opérateur, gérant)."""

from django.contrib import messages
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import permission_required
from apps.core.layout import layout_context

from . import services
from .forms import CategoryForm, OptionFormSet, OptionGroupForm, ProductForm
from .models import Category, OptionGroup, Product


@permission_required("catalog.manage")
def product_list(request: HttpRequest) -> HttpResponse:
    products = (
        Product.objects.select_related("category")
        .prefetch_related("prices")
        .order_by("category__sort_order", "sort_order", "name")
    )
    category_id = request.GET.get("categorie", "")
    if category_id.isdigit():
        products = products.filter(category_id=int(category_id))
    if q := request.GET.get("q", "").strip():
        products = products.filter(Q(name__icontains=q) | Q(short_name__icontains=q))
    categories = Category.objects.annotate(product_count=Count("products")).order_by(
        "sort_order", "name"
    )
    return render(
        request,
        "catalog/product_list.html",
        {
            "products": products,
            "categories": categories,
            "category_id": category_id,
            "q": q,
            "nav_active": "catalogue",
        },
    )


def _product_form(request: HttpRequest, product: Product) -> HttpResponse:
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == "POST" and form.is_valid():
        product = form.save(commit=False)
        services.save_product(
            request.user,
            product,
            prices=form.prices(),
            option_groups=list(form.cleaned_data["option_groups"]),
            photo=form.cleaned_data.get("new_photo"),
            remove_photo=form.cleaned_data.get("remove_photo", False),
            request=request,
        )
        messages.success(
            request,
            f"« {product.name} » enregistré. Il apparaît aussitôt dans la grille de saisie.",
        )
        return redirect("catalog:list")
    return render(
        request,
        "catalog/product_form.html",
        {"form": form, "product": product, "nav_active": "catalogue"},
    )


@permission_required("catalog.manage")
def product_create(request: HttpRequest) -> HttpResponse:
    return _product_form(request, Product())


@permission_required("catalog.manage")
def product_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _product_form(request, get_object_or_404(Product, pk=pk))


# --------------------------------------------------------------- options
@permission_required("catalog.manage")
def option_group_list(request: HttpRequest) -> HttpResponse:
    groups = OptionGroup.objects.prefetch_related("options", "products").order_by(
        "sort_order", "name"
    )
    return render(
        request, "catalog/option_group_list.html", {"groups": groups, "nav_active": "catalogue"}
    )


def _option_group_form(request: HttpRequest, group: OptionGroup) -> HttpResponse:
    form = OptionGroupForm(request.POST or None, instance=group)
    formset = OptionFormSet(request.POST or None, instance=group, prefix="o")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        for warning in services.save_option_group(request.user, form, formset, request=request):
            messages.warning(request, warning)
        messages.success(request, f"Options « {form.instance.name} » enregistrées.")
        return redirect("catalog:option_groups")
    return render(
        request,
        "catalog/option_group_form.html",
        {
            "form": form,
            "formset": formset,
            "group": group,
            "nav_active": "catalogue",
        },
    )


@permission_required("catalog.manage")
def option_group_create(request: HttpRequest) -> HttpResponse:
    return _option_group_form(request, OptionGroup())


@permission_required("catalog.manage")
def option_group_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _option_group_form(request, get_object_or_404(OptionGroup, pk=pk))


# ------------------------------------------------------------ catégories
@permission_required("catalog.manage")
def category_list(request: HttpRequest) -> HttpResponse:
    edit_id = request.GET.get("modifier", "")
    instance = Category.objects.filter(pk=int(edit_id)).first() if edit_id.isdigit() else None
    form = CategoryForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Catégorie « {form.instance.name} » enregistrée.")
        return redirect("catalog:categories")
    categories = Category.objects.order_by("sort_order", "name")
    return render(
        request,
        "catalog/category_list.html",
        {
            "categories": categories,
            "form": form,
            "editing": instance,
            "nav_active": "catalogue",
        },
    )


# ---------------------------------------------------- produits épuisés
@permission_required("catalog.sold_out")
def sold_out_board(request: HttpRequest) -> HttpResponse:
    """Écran « Épuisés » (maquette cuisine) : un toucher bascule épuisé / disponible (EF-14)."""
    categories = (
        Category.objects.filter(is_active=True)
        .prefetch_related("products")
        .order_by("sort_order", "name")
    )
    sections = [(c, [p for p in c.products.all() if p.is_active]) for c in categories]
    return render(
        request,
        "catalog/sold_out_board.html",
        {
            "sections": [s for s in sections if s[1]],
            **layout_context(request, nav_active="catalogue"),
        },
    )


@require_POST
@permission_required("catalog.sold_out")
def toggle_availability(request: HttpRequest, pk: int) -> HttpResponse:
    product = get_object_or_404(Product, pk=pk, is_active=True)
    services.set_availability(request.user, product, not product.is_available, request=request)
    if request.htmx:  # type: ignore[attr-defined]
        partial = "sold_out_tile" if request.POST.get("tile") else "availability_button"
        return render(request, f"catalog/partials/{partial}.html", {"product": product})
    messages.success(
        request, f"« {product.name} » : {'disponible' if product.is_available else 'épuisé'}."
    )
    return redirect(request.POST.get("next") or "catalog:sold_out")


@require_POST
@permission_required("catalog.sold_out")
def make_all_available(request: HttpRequest) -> HttpResponse:
    count = services.make_everything_available(request.user, request=request)
    messages.success(
        request,
        f"{count} produit{'s' if count > 1 else ''} remis en vente."
        if count
        else "Tout était déjà disponible.",
    )
    return redirect("catalog:sold_out")
