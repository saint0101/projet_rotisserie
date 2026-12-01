"""Indicateurs du tableau de bord (T-48, EF-38, CDC §6.1) : KPI-01 à KPI-15, opérations en direct.

Règles communes (CDC §6.1, HYPOTHESE Q-51) :
- une commande appartient à la période de son heure de validation (t_validation), à l'heure
  d'Abidjan ; une commande ressaisie (EF-57) compte avec son heure déclarée ;
- les brouillons ne comptent jamais ; « livrées » = statut « Livrée » (remise comprise) ;
- les durées (KPI-06 à KPI-11) excluent les commandes ressaisies, dont les heures réelles
  d'étape sont inconnues ;
- médiane = `statistics.median` ; 9e décile = rang le plus proche (⌈0,9 n⌉-ième valeur triée).

Le calcul est fait en Python sur les commandes de la période (quelques centaines par jour) :
une seule lecture par table, et un recalcul manuel donne exactement les mêmes chiffres.
"""

import datetime as dt
import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from django.contrib.auth import get_user_model
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.accounts.models import Role
from apps.catalog.models import Product
from apps.core.templatetags.ui import fcfa
from apps.delivery.models import CashSession, DeliveryAttempt
from apps.orders.models import Order, OrderLine, OrderStatus
from apps.payments.models import Payment, PaymentMethod
from apps.settings_app.models import BusinessSettings

S = OrderStatus
ENTRY_TARGET_SECONDS = 35  # KPI-09 : commande type en 35 s ou moins (R1)
SLOT_MINUTES = 15  # KPI-05
PEAK_FROM = dt.time(11, 0)  # KPI-05 : « dès 11 h »


# ------------------------------------------------------------------ outils
def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def p90(values: list[float]) -> float | None:
    """9e décile au rang le plus proche : 9 valeurs sur 10 sont inférieures ou égales."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(0.9 * len(ordered)) - 1]


def ratio(part: float, whole: float) -> float | None:
    return part / whole if whole else None


def minutes(delta: dt.timedelta) -> float:
    return delta.total_seconds() / 60


def kpi_moment(order: Order) -> dt.datetime:
    return order.declared_at if order.is_reentered and order.declared_at else order.validated_at  # type: ignore[return-value]


def day_bounds(day: dt.date, until: dt.time | None = None) -> tuple[dt.datetime, dt.datetime]:
    """Début du jour à Abidjan, et fin (minuit suivant, ou l'heure `until` du même jour)."""
    start = timezone.make_aware(dt.datetime.combine(day, dt.time.min))
    end = (
        timezone.make_aware(dt.datetime.combine(day, until))
        if until is not None
        else start + dt.timedelta(days=1)
    )
    return start, end


def period_orders(start: dt.datetime, end: dt.datetime) -> Any:
    """Commandes de la période selon l'heure de référence des KPI (validation ou heure déclarée)."""
    return Order.objects.exclude(status=S.BROUILLON).filter(
        Q(is_reentered=False, validated_at__gte=start, validated_at__lt=end)
        | Q(is_reentered=True, declared_at__gte=start, declared_at__lt=end)
    )


# ------------------------------------------------------------------ KPI d'une période
@dataclass
class CourierActivity:
    name: str
    runs: int = 0
    failures: int = 0
    trip_median: float | None = None
    cash: int = 0


@dataclass
class Kpis:
    start: dt.datetime
    end: dt.datetime
    validated: int = 0
    delivered: int = 0
    revenue: int = 0  # KPI-01
    by_channel: dict[str, tuple[int, int]] = field(default_factory=dict)  # KPI-02 : (nb, CA)
    basket: float | None = None  # KPI-03
    top: list[tuple[str, int]] = field(default_factory=list)  # KPI-04
    flop: list[tuple[str, int]] = field(default_factory=list)
    slots: list[tuple[dt.time, int]] = field(default_factory=list)  # KPI-05
    kitchen_wait_median: float | None = None  # KPI-06 (min)
    kitchen_wait_p90: float | None = None
    prep_median: float | None = None  # KPI-07
    delivery_median: float | None = None  # KPI-08
    delivery_p90: float | None = None
    delivery_by_group: list[tuple[str, str, float | None, float | None, int]] = field(
        default_factory=list
    )  # (canal, mode, médiane, p90, nb)
    entry_median: float | None = None  # KPI-09 (s)
    entry_fast_share: float | None = None
    platform_lag_median: float | None = None  # KPI-10 (min)
    on_time_share: float | None = None  # KPI-11
    on_time_count: tuple[int, int] = (0, 0)
    cash_share: float | None = None  # KPI-12
    cancel_rate: float | None = None  # KPI-13
    cancelled: int = 0
    cancel_reasons: list[tuple[str, int]] = field(default_factory=list)
    failure_rate: float | None = None  # KPI-14
    departures: int = 0
    failures: int = 0
    couriers: list[CourierActivity] = field(default_factory=list)  # KPI-15


def compute(start: dt.datetime, end: dt.datetime) -> Kpis:
    """KPI-01 à KPI-15 sur [start, end[ (bornes à l'heure d'Abidjan)."""
    k = Kpis(start, end)
    orders = list(
        period_orders(start, end).select_related("channel", "delivery", "cancellation_reason")
    )
    ids = [o.pk for o in orders]
    delivered = [o for o in orders if o.status == S.LIVREE]
    timed = [o for o in orders if not o.is_reentered]
    k.validated, k.delivered = len(orders), len(delivered)

    # KPI-01 à KPI-03 : ventes (commandes livrées, frais de livraison compris)
    k.revenue = sum(o.total for o in delivered)
    per_channel: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for o in delivered:
        per_channel[o.channel.label][0] += 1
        per_channel[o.channel.label][1] += o.total
    k.by_channel = {
        label: (n, ca) for label, (n, ca) in sorted(per_channel.items(), key=lambda x: -x[1][0])
    }
    k.basket = ratio(k.revenue, k.delivered)

    # KPI-04 : top 5 et flop 5 (quantités vendues sur les commandes livrées ; flop parmi les
    # produits actifs, y compris ceux à 0)
    sold: Counter[str] = Counter()
    for name, qty in OrderLine.objects.filter(order__in=[o.pk for o in delivered]).values_list(
        "product_name", "quantity"
    ):
        sold[name] += qty
    k.top = [(n, q) for n, q in sold.most_common(5)]
    catalog = {
        name: sold.get(name, 0)
        for name in Product.objects.filter(is_active=True).values_list("name", flat=True)
    }
    for name, qty in sold.items():
        catalog.setdefault(name, qty)
    k.flop = sorted(catalog.items(), key=lambda x: (x[1], x[0]))[:5]

    # KPI-05 : commandes validées par tranche de 15 min, dès 11 h
    k.slots = _slots([timezone.localtime(kpi_moment(o)) for o in orders], start, end)

    # KPI-06, KPI-07 : cuisine
    waits = [
        minutes(o.prep_started_at - o.validated_at)
        for o in timed
        if o.prep_started_at and o.validated_at
    ]
    k.kitchen_wait_median, k.kitchen_wait_p90 = median(waits), p90(waits)
    k.prep_median = median(
        [minutes(o.ready_at - o.prep_started_at) for o in timed if o.ready_at and o.prep_started_at]
    )

    # KPI-08 : commande → livrée (t_plateforme s'il est connu), global puis par canal et mode
    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    lead_times = []
    for o in timed:
        if o.status != S.LIVREE or not o.delivered_at:
            continue
        value = minutes(o.delivered_at - (o.platform_time or o.validated_at))
        lead_times.append(value)
        delivery = getattr(o, "delivery", None)
        mode = delivery.get_mode_display() if delivery else "À emporter / sur place"
        groups[(o.channel.label, mode)].append(value)
    k.delivery_median, k.delivery_p90 = median(lead_times), p90(lead_times)
    k.delivery_by_group = [
        (ch, mode, median(v), p90(v), len(v)) for (ch, mode), v in sorted(groups.items())
    ]

    # KPI-09 : durée de saisie
    entries = [(o.validated_at - o.opened_at).total_seconds() for o in timed if o.validated_at]
    k.entry_median = median(entries)
    k.entry_fast_share = ratio(sum(1 for s in entries if s <= ENTRY_TARGET_SECONDS), len(entries))

    # KPI-10 : retard de ressaisie plateforme
    k.platform_lag_median = median(
        [minutes(o.opened_at - o.platform_time) for o in timed if o.platform_time]
    )

    # KPI-11 : délai annoncé tenu
    promised = [o for o in timed if o.status == S.LIVREE and o.estimated_minutes and o.delivered_at]
    on_time = sum(
        1 for o in promised if minutes(o.delivered_at - o.validated_at) <= o.estimated_minutes
    )
    k.on_time_count = (on_time, len(promised))
    k.on_time_share = ratio(on_time, len(promised))

    # KPI-12 : part des espèces dans le CA
    cash = (
        Payment.objects.filter(
            order__in=[o.pk for o in delivered], method=PaymentMethod.ESPECES
        ).aggregate(total=Sum("amount"))["total"]
        or 0
    )
    k.cash_share = ratio(cash, k.revenue)

    # KPI-13 : annulations après validation, par motif
    cancelled = [o for o in orders if o.status == S.ANNULEE]
    k.cancelled = len(cancelled)
    k.cancel_rate = ratio(k.cancelled, k.validated)
    k.cancel_reasons = Counter(
        str(o.cancellation_reason or "Sans motif") for o in cancelled
    ).most_common()

    # KPI-14, KPI-15 : tentatives de livraison
    attempts = list(
        DeliveryAttempt.objects.filter(delivery__order__in=ids).select_related("courier")
    )
    k.departures = len(attempts)
    k.failures = sum(1 for a in attempts if a.outcome == DeliveryAttempt.Outcome.ECHEC)
    k.failure_rate = ratio(k.failures, k.departures)
    k.couriers = _couriers(attempts, ids)
    return k


def _slots(
    moments: Iterable[dt.datetime], start: dt.datetime, end: dt.datetime
) -> list[tuple[dt.time, int]]:
    counts: Counter[dt.time] = Counter()
    for m in moments:
        counts[dt.time(m.hour, m.minute - m.minute % SLOT_MINUTES)] += 1
    local_start = timezone.localtime(start)
    first = dt.datetime.combine(local_start.date(), PEAK_FROM)
    if counts:
        earliest = min(counts)
        first = min(first, dt.datetime.combine(local_start.date(), earliest))
    last_moment = timezone.localtime(min(end, timezone.now()) if end > start else end)
    last = dt.datetime.combine(local_start.date(), max([*counts, PEAK_FROM]))
    if last_moment.date() == local_start.date():
        last = max(last, dt.datetime.combine(local_start.date(), last_moment.time()))
    slots = []
    cursor = first
    while cursor <= last and cursor.date() == local_start.date():
        slot = cursor.time()
        slots.append((slot, counts.get(slot, 0)))
        cursor += dt.timedelta(minutes=SLOT_MINUTES)
    return slots


def _couriers(attempts: list[DeliveryAttempt], order_ids: list[int]) -> list[CourierActivity]:
    by_courier: dict[int, CourierActivity] = {}
    trips: dict[int, list[float]] = defaultdict(list)
    for a in attempts:
        if a.courier is None:
            continue
        row = by_courier.setdefault(a.courier_id, CourierActivity(a.courier.get_full_name()))  # type: ignore[arg-type]
        if a.outcome == DeliveryAttempt.Outcome.LIVREE:
            row.runs += 1
            if a.ended_at:
                trips[a.courier_id].append(minutes(a.ended_at - a.departed_at))  # type: ignore[index]
        elif a.outcome == DeliveryAttempt.Outcome.ECHEC:
            row.failures += 1
    cash = (
        Payment.objects.filter(
            order__in=order_ids,
            method=PaymentMethod.ESPECES,
            collected_by_courier__isnull=False,
        )
        .values("collected_by_courier")
        .annotate(total=Sum("amount"))
    )
    for total in cash:
        if total["collected_by_courier"] in by_courier:
            by_courier[total["collected_by_courier"]].cash = total["total"]
    for courier_id, activity in by_courier.items():
        activity.trip_median = median(trips[courier_id])
    return sorted(by_courier.values(), key=lambda r: (-r.runs, r.name))


# ------------------------------------------------------------------ « Journée » : cartes vs veille
@dataclass
class Card:
    code: str
    label: str
    value: str
    yesterday: str
    delta: str = ""
    tone: str = "neutral"  # good / bad / neutral
    arrow: str = "minus"
    help: str = ""


def _fmt(value: float | None, kind: str) -> str:
    if value is None:
        return "—"
    if kind == "fcfa":
        return fcfa(round(value))
    if kind == "pct":
        return f"{round(value * 100)} %"
    if kind == "min":
        return f"{math.ceil(value)} min" if value >= 1 else "< 1 min"
    if kind == "s":
        return f"{round(value)} s"
    return str(round(value))


def card(
    code: str,
    label: str,
    cur: float | None,
    prev: float | None,
    kind: str,
    better: int,
    help: str = "",
) -> Card:
    """`better` : +1 si une hausse est une bonne nouvelle, -1 si c'est une baisse, 0 si neutre."""
    c = Card(
        code,
        label,
        _fmt(cur, kind),
        f"hier {_fmt(prev, kind)}" if prev is not None else "",
        help=help,
    )
    if cur is None or prev is None:
        return c
    diff = cur - prev
    if abs(diff) < 1e-9:
        c.delta = "="
        return c
    sign = "+" if diff > 0 else "−"
    if kind == "pct":
        c.delta = f"{sign}{abs(round(diff * 100))} pts"
    elif kind == "min":
        c.delta = f"{sign}{abs(round(diff))} min"
    elif kind == "s":
        c.delta = f"{sign}{abs(round(diff))} s"
    elif prev:
        c.delta = f"{sign}{abs(round(diff / prev * 100))} %"
    else:
        return c  # hier à 0 : pas de pourcentage d'évolution
    c.arrow = "arrow-up" if diff > 0 else "arrow-down"
    trend = (1 if diff > 0 else -1) * better
    c.tone = "good" if trend > 0 else "bad" if trend < 0 else "neutral"
    return c


@dataclass
class Day:
    today: Kpis
    yesterday: Kpis
    until: dt.datetime
    groups: list[tuple[str, list[Card]]]
    channels: list[dict[str, Any]]
    slots: list[dict[str, Any]]
    p90_text: str = ""
    cash_text: str = ""


def journee(day: dt.date | None = None, now: dt.datetime | None = None) -> Day:
    """Aujourd'hui jusqu'à maintenant, comparé à hier à la même heure (EF-38, tableau « Journée »).

    Pour un jour passé, la journée entière est comparée à la veille entière.
    """
    now = timezone.localtime(now or timezone.now())
    day = day or now.date()
    until = now.time() if day == now.date() else None
    today = compute(*day_bounds(day, until))
    yesterday = compute(*day_bounds(day - dt.timedelta(days=1), until))
    t, h = today, yesterday
    channel_text = " · ".join(f"{label} {n}" for label, (n, _) in t.by_channel.items())
    reasons = ", ".join(label for label, _ in t.cancel_reasons)
    groups = [
        (
            "Ventes",
            [
                card(
                    "KPI-01",
                    "Chiffre d'affaires",
                    t.revenue,
                    h.revenue,
                    "fcfa",
                    1,
                    "Commandes livrées, frais compris",
                ),
                card("KPI-02", "Commandes livrées", t.delivered, h.delivered, "n", 0, channel_text),
                card("KPI-03", "Panier moyen", t.basket, h.basket, "fcfa", 1),
                card(
                    "KPI-12",
                    "Part des espèces",
                    t.cash_share,
                    h.cash_share,
                    "pct",
                    -1,
                    "Objectif : la réduire",
                ),
            ],
        ),
        (
            "Cuisine et livraison",
            [
                card(
                    "KPI-06",
                    "Attente avant préparation",
                    t.kitchen_wait_median,
                    h.kitchen_wait_median,
                    "min",
                    -1,
                    f"Médiane · 9 sur 10 en {_fmt(t.kitchen_wait_p90, 'min')}",
                ),
                card(
                    "KPI-07",
                    "Durée de préparation",
                    t.prep_median,
                    h.prep_median,
                    "min",
                    -1,
                    "Médiane",
                ),
                card(
                    "KPI-08",
                    "Commande → livrée",
                    t.delivery_median,
                    h.delivery_median,
                    "min",
                    -1,
                    f"Médiane · 9 sur 10 en moins de {_fmt(t.delivery_p90, 'min')}",
                ),
                card(
                    "KPI-11",
                    "Délai annoncé tenu",
                    t.on_time_share,
                    h.on_time_share,
                    "pct",
                    1,
                    f"{t.on_time_count[0]} sur {t.on_time_count[1]} livrées dans le délai",
                ),
                card(
                    "KPI-14",
                    "Échecs de livraison",
                    t.failure_rate,
                    h.failure_rate,
                    "pct",
                    -1,
                    f"{t.failures} sur {t.departures} départs",
                ),
            ],
        ),
        (
            "Saisie et caisse",
            [
                card(
                    "KPI-09",
                    "Durée de saisie",
                    t.entry_median,
                    h.entry_median,
                    "s",
                    -1,
                    f"{_fmt(t.entry_fast_share, 'pct')} en 35 s ou moins",
                ),
                card(
                    "KPI-10",
                    "Retard de ressaisie plateforme",
                    t.platform_lag_median,
                    h.platform_lag_median,
                    "min",
                    -1,
                    "Médiane, Yango et Glovo",
                ),
                card(
                    "KPI-13",
                    "Taux d'annulation",
                    t.cancel_rate,
                    h.cancel_rate,
                    "pct",
                    -1,
                    f"Motifs : {reasons}" if reasons else "Aucune annulation",
                ),
            ],
        ),
    ]
    labels = list(dict.fromkeys([*t.by_channel, *h.by_channel]))
    top = max(
        [
            1,
            *(t.by_channel.get(lb, (0, 0))[0] for lb in labels),
            *(h.by_channel.get(lb, (0, 0))[0] for lb in labels),
        ]
    )
    channels = [
        {
            "label": lb,
            "n": t.by_channel.get(lb, (0, 0))[0],
            "ca": t.by_channel.get(lb, (0, 0))[1],
            "yesterday": h.by_channel.get(lb, (0, 0))[0],
            "pct": t.by_channel.get(lb, (0, 0))[0] * 100 // top,
            "pct_yesterday": h.by_channel.get(lb, (0, 0))[0] * 100 // top,
        }
        for lb in labels
    ]
    y_slots = dict(h.slots)
    peak = max([1, *(n for _, n in t.slots), *y_slots.values()])
    slot_rows: list[dict[str, Any]] = [
        {
            "time": s,
            "n": n,
            "yesterday": y_slots.get(s, 0),
            "pct": n * 100 // peak,
            "pct_yesterday": y_slots.get(s, 0) * 100 // peak,
        }
        for s, n in t.slots
    ]
    return Day(
        today,
        yesterday,
        now,
        groups,
        channels,
        slot_rows,
        p90_text=_fmt(today.delivery_p90, "min"),
        cash_text=_fmt(today.cash_share, "pct"),
    )


# ------------------------------------------------------------------ « En direct »
def live() -> dict[str, Any]:
    """Opérations en direct (CDC §6.2) : statuts, retards, livreurs, épuisés, CA du jour."""
    settings_ = BusinessSettings.load()
    now = timezone.now()
    start, end = day_bounds(timezone.localdate())
    today = period_orders(start, end)
    counts = dict(today.values_list("status").annotate(n=Count("id")))
    late_limit = now - dt.timedelta(minutes=settings_.kitchen_alert_minutes)
    late = list(
        Order.objects.in_kitchen_queue()
        .filter(validated_at__lt=late_limit)
        .select_related("channel")
    )
    for o in late:
        o.waiting = int(minutes(now - o.validated_at))  # type: ignore[attr-defined,operator]
    User = get_user_model()
    runs = dict(
        Order.objects.filter(status__in=[S.PRETE, S.EN_LIVRAISON], delivery__courier__isnull=False)
        .values_list("delivery__courier")
        .annotate(n=Count("id"))
    )
    pockets = {
        s.courier_id: s.expected_amount - (s.deposited or 0)
        for s in CashSession.objects.filter(status=CashSession.Status.OUVERTE).annotate(
            deposited=Sum("deposits__amount")
        )
    }
    couriers = [
        {
            "user": u,
            "available": getattr(getattr(u, "courier_profile", None), "is_available", True),
            "runs": runs.get(u.pk, 0),
            "pocket": pockets.get(u.pk, 0),
            "over_cap": pockets.get(u.pk, 0) > settings_.courier_cash_cap,
        }
        for u in User.objects.filter(role=Role.LIVREUR, is_active=True).select_related(
            "courier_profile"
        )
    ]
    by_channel = (
        today.exclude(status=S.ANNULEE)
        .values("channel__label")
        .annotate(n=Count("id"))
        .order_by("-n")
    )
    revenue = today.filter(status=S.LIVREE).aggregate(total=Sum("total"))["total"] or 0
    statuses = [
        (S.VALIDEE, "Validées"),
        (S.EN_PREPARATION, "En préparation"),
        (S.PRETE, "Prêtes"),
        (S.EN_LIVRAISON, "En livraison"),
        (S.LIVREE, "Livrées"),
        (S.ECHEC, "Échecs"),
        (S.ANNULEE, "Annulées"),
    ]
    return {
        "revenue": revenue,
        "in_progress": sum(
            counts.get(s, 0) for s in (S.VALIDEE, S.EN_PREPARATION, S.PRETE, S.EN_LIVRAISON)
        ),
        "statuses": [(code, label, counts.get(code, 0)) for code, label in statuses],
        "late": late,
        "alert_minutes": settings_.kitchen_alert_minutes,
        "couriers": couriers,
        "available_couriers": sum(1 for c in couriers if c["available"] and not c["runs"]),
        "by_channel": list(by_channel),
        "sold_out": list(
            Product.objects.filter(is_active=True, is_available=False).order_by("name")
        ),
        "pending_closings": CashSession.objects.filter(status=CashSession.Status.A_VALIDER).count(),
        "now": timezone.localtime(now),
    }


# ------------------------------------------------------------------ rapprochement (T-49, KPI-16)
def week_start(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


@dataclass
class SourceRow:
    channel: Any
    tool_orders: int
    tool_amount: int
    declared_orders: int | None
    declared_amount: int | None

    @property
    def missing(self) -> int | None:
        """Commandes présentes sur le relevé, absentes de l'outil (positif = à ressaisir)."""
        return None if self.declared_orders is None else self.declared_orders - self.tool_orders

    @property
    def amount_gap(self) -> int | None:
        return None if self.declared_amount is None else self.declared_amount - self.tool_amount

    @property
    def coverage(self) -> float | None:
        return ratio(self.tool_orders, self.declared_orders) if self.declared_orders else None

    @property
    def state(self) -> str:
        if self.declared_orders is None:
            return "todo"
        return "ok" if self.missing == 0 and self.amount_gap == 0 else "gap"


@dataclass
class Reconciliation:
    start: dt.date
    end: dt.date
    rows: list[SourceRow]

    @property
    def coverage(self) -> float | None:
        """KPI-16 : commandes saisies ÷ commandes des relevés (sources renseignées seulement)."""
        filled = [r for r in self.rows if r.declared_orders is not None]
        return ratio(
            sum(r.tool_orders for r in filled), sum(r.declared_orders or 0 for r in filled)
        )

    @property
    def missing(self) -> int:
        return sum(max(0, r.missing or 0) for r in self.rows)

    @property
    def amount_gap(self) -> int:
        return sum(r.amount_gap or 0 for r in self.rows)


def reconciliation_sources() -> Any:
    from apps.settings_app.models import Channel

    return Channel.objects.filter(is_active=True).filter(Q(is_platform=True) | Q(is_counter=True))


def reconciliation(monday: dt.date) -> Reconciliation:
    """Semaine du lundi au dimanche : outil (commandes non annulées) contre relevés saisis."""
    from .models import ChannelStatement

    sunday = monday + dt.timedelta(days=6)
    start, _ = day_bounds(monday)
    _, end = day_bounds(sunday)
    tool = {
        row["channel"]: (row["n"], row["amount"] or 0)
        for row in period_orders(start, end)
        .exclude(status=S.ANNULEE)
        .values("channel")
        .annotate(n=Count("id"), amount=Sum("total"))
    }
    statements = {
        s.channel_id: s
        for s in ChannelStatement.objects.filter(period_start=monday, period_end=sunday)
    }
    rows = []
    for channel in reconciliation_sources():
        n, amount = tool.get(channel.pk, (0, 0))
        st = statements.get(channel.pk)
        rows.append(
            SourceRow(
                channel,
                n,
                amount,
                st.declared_orders if st else None,
                st.declared_amount if st else None,
            )
        )
    return Reconciliation(monday, sunday, rows)


def save_statements(
    actor: Any, monday: dt.date, values: dict[int, tuple[int, int]], *, note: str = ""
) -> int:
    """Enregistre les totaux des relevés {canal: (commandes, montant)} pour la semaine."""
    from django.db import transaction

    from .models import ChannelStatement

    sources = {c.pk: c for c in reconciliation_sources()}
    sunday = monday + dt.timedelta(days=6)
    saved = 0
    with transaction.atomic():
        for channel_id, (orders, amount) in values.items():
            if channel_id not in sources or orders < 0 or amount < 0:
                continue
            ChannelStatement.objects.update_or_create(
                channel=sources[channel_id],
                period_start=monday,
                period_end=sunday,
                defaults={
                    "declared_orders": orders,
                    "declared_amount": amount,
                    "entered_by": actor,
                    "note": note[:500],
                },
            )
            saved += 1
    return saved
