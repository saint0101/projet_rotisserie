"""Exports des données au format ouvert, CSV ou Excel (EF-58, T-07).

Chaque jeu de données est un en-tête + un générateur de lignes, lu par itérateur
(pas de chargement complet en mémoire). Heures à Abidjan, montants en F CFA entiers.
"""

import csv
import datetime as dt
import io
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from django.db.models import Prefetch, QuerySet
from django.http import HttpResponse, StreamingHttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font

from apps.catalog.models import Product, ProductPrice
from apps.customers.models import Address, Customer
from apps.orders.models import Order, OrderLine
from apps.settings_app.models import PriceList

Row = list[Any]


@dataclass(frozen=True)
class Period:
    key: str
    label: str
    start: dt.date | None
    end: dt.date | None


def period(key: str, today: dt.date | None = None) -> Period:
    today = today or timezone.localdate()
    if key == "jour":
        return Period(key, "Aujourd'hui", today, today)
    if key == "7j":
        return Period(key, "7 derniers jours", today - dt.timedelta(days=6), today)
    if key == "mois":
        return Period(key, "Ce mois", today.replace(day=1), today)
    return Period("tout", "Tout l'historique", None, None)


PERIOD_CHOICES = [
    ("jour", "Aujourd'hui"),
    ("7j", "7 derniers jours"),
    ("mois", "Ce mois"),
    ("tout", "Tout l'historique"),
]


def _local(value: dt.datetime | None) -> str:
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M:%S") if value else ""


def _orders(p: Period) -> QuerySet[Order]:
    qs = Order.objects.select_related("channel", "delivery_zone", "created_by").order_by(
        "service_date", "daily_number"
    )
    if p.start:
        qs = qs.filter(service_date__gte=p.start, service_date__lte=p.end)
    return qs


def orders_rows(p: Period) -> Iterator[Row]:
    for o in _orders(p).iterator(chunk_size=500):
        yield [
            o.service_date.isoformat(),
            o.short_number,
            str(o.public_id),
            o.channel.label,
            o.get_status_display(),
            o.get_fulfillment_display(),
            o.customer_name,
            o.customer_phone,
            o.delivery_zone.name if o.delivery_zone else "",
            o.items_total,
            o.delivery_fee,
            o.discount_amount,
            o.total,
            o.get_payment_method_display() if o.payment_method else "",
            o.get_payment_status_display(),
            o.platform_reference,
            "oui" if o.is_reentered else "non",
            _local(o.opened_at),
            _local(o.validated_at),
            _local(o.prep_started_at),
            _local(o.ready_at),
            _local(o.departed_at),
            _local(o.delivered_at),
            _local(o.cancelled_at),
            o.created_by.get_full_name() or o.created_by.username,
        ]


def lines_rows(p: Period) -> Iterator[Row]:
    qs = (
        OrderLine.objects.filter(order__in=_orders(p))
        .select_related("order", "order__channel")
        .prefetch_related("options")
        .order_by("order__service_date", "order__daily_number", "position")
    )
    for line in qs.iterator(chunk_size=500):
        yield [
            line.order.service_date.isoformat(),
            line.order.short_number,
            line.order.channel.label,
            line.product_id,
            line.product_name,
            line.quantity,
            line.unit_price,
            line.options_unit_total,
            line.line_total,
            " · ".join(f"{o.group_name} : {o.option_name}" for o in line.options.all()),
            line.note,
        ]


def customers_rows(p: Period) -> Iterator[Row]:
    qs = (
        Customer.objects.filter(is_anonymized=False)
        .prefetch_related(
            "phones",
            Prefetch("addresses", queryset=Address.objects.select_related("neighborhood", "zone")),
        )
        .order_by("name")
    )
    for c in qs.iterator(chunk_size=500):
        address = next(iter(c.addresses.all()), None)
        yield [
            c.pk,
            c.name,
            " / ".join(ph.number for ph in c.phones.all()),
            str(address.neighborhood) if address and address.neighborhood else "",
            str(address.zone) if address and address.zone else "",
            address.landmark if address else "",
            "oui" if c.marketing_consent else "non",
            _local(c.marketing_consent_at),
            _local(c.last_order_at),
        ]


def catalog_rows(p: Period) -> Iterator[Row]:
    qs = Product.objects.select_related("category").prefetch_related(
        Prefetch("prices", queryset=ProductPrice.objects.all())
    )
    for product in qs.iterator(chunk_size=500):
        prices = {pp.price_list: pp.amount for pp in product.prices.all()}
        yield [
            product.pk,
            product.category.name,
            product.name,
            product.short_name,
            prices.get(PriceList.DIRECT, ""),
            prices.get(PriceList.YANGO_FOOD, ""),
            prices.get(PriceList.GLOVO, ""),
            "oui" if product.is_available else "épuisé",
            "oui" if product.is_active else "non",
        ]


@dataclass(frozen=True)
class Dataset:
    key: str
    title: str
    description: str
    header: list[str]
    rows: Callable[[Period], Iterable[Row]]
    uses_period: bool = True


DATASETS: dict[str, Dataset] = {
    d.key: d
    for d in (
        Dataset(
            "commandes",
            "Commandes",
            "Une ligne par commande : canal, statut, montants, paiement, horodatages.",
            [
                "Jour",
                "N°",
                "Identifiant",
                "Canal",
                "Statut",
                "Mode",
                "Client",
                "Téléphone",
                "Zone",
                "Articles",
                "Frais",
                "Remise",
                "Total",
                "Moyen de paiement",
                "Paiement",
                "Réf. plateforme",
                "Ressaisie",
                "Saisie",
                "Validation",
                "Début préparation",
                "Prête",
                "Départ",
                "Livraison",
                "Annulation",
                "Saisie par",
            ],
            orders_rows,
        ),
        Dataset(
            "lignes",
            "Lignes de commande",
            "Une ligne par article vendu, avec ses options (analyse des ventes).",
            [
                "Jour",
                "N°",
                "Canal",
                "Id produit",
                "Produit",
                "Quantité",
                "Prix unitaire",
                "Suppléments",
                "Total",
                "Options",
                "Note",
            ],
            lines_rows,
        ),
        Dataset(
            "clients",
            "Clients",
            "Fiches clients : téléphones, quartier, repère, consentement.",
            [
                "Id",
                "Nom",
                "Téléphones",
                "Quartier",
                "Zone",
                "Repère",
                "Consentement",
                "Consenti le",
                "Dernière commande",
            ],
            customers_rows,
            uses_period=False,
        ),
        Dataset(
            "catalogue",
            "Catalogue",
            "Produits et prix par canal.",
            [
                "Id",
                "Catégorie",
                "Produit",
                "Nom court",
                "Prix direct",
                "Prix Yango Food",
                "Prix Glovo",
                "Disponible",
                "Actif",
            ],
            catalog_rows,
            uses_period=False,
        ),
    )
}


def filename(dataset: Dataset, p: Period, ext: str) -> str:
    stamp = timezone.localdate().isoformat()
    suffix = f"_{p.key}" if dataset.uses_period else ""
    return f"tasty-roasty_{dataset.key}{suffix}_{stamp}.{ext}"


# Injection de formules (CSV/Excel) : un nom de client saisi « =HYPERLINK(...) » s'exécuterait
# à l'ouverture de l'export sur le poste du gérant. Les textes concernés sont neutralisés.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value: Any) -> Any:
    """CSV : apostrophe devant un texte qu'un tableur lirait comme une formule (OWASP)."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def xlsx_cells(sheet: Any, row: Row) -> list[Any]:
    """Excel : un texte reste du texte (openpyxl écrit en formule tout texte commençant par =)."""
    cells: list[Any] = []
    for value in row:
        if isinstance(value, str) and value.startswith("="):
            cell = WriteOnlyCell(sheet, value=value)
            cell.data_type = "s"
            cells.append(cell)
        else:
            cells.append(value)
    return cells


class _Echo:
    def write(self, value: str) -> str:
        return value


def csv_response(dataset: Dataset, p: Period) -> StreamingHttpResponse:
    """CSV UTF-8 (avec BOM pour Excel), séparateur virgule : format ouvert, réversible."""
    writer = csv.writer(_Echo())

    def stream() -> Iterator[str]:
        yield "﻿"
        yield writer.writerow(dataset.header)
        for row in dataset.rows(p):
            yield writer.writerow([csv_safe(value) for value in row])

    response = StreamingHttpResponse(stream(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename(dataset, p, "csv")}"'
    return response


def xlsx_response(dataset: Dataset, p: Period) -> HttpResponse:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(dataset.title[:31])
    header = []
    for title in dataset.header:
        cell = WriteOnlyCell(sheet, value=title)
        cell.font = Font(bold=True)
        header.append(cell)
    sheet.append(header)
    for row in dataset.rows(p):
        sheet.append(xlsx_cells(sheet, row))
    buffer = io.BytesIO()
    workbook.save(buffer)
    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename(dataset, p, "xlsx")}"'
    return response
