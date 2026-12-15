"""manage.py seed_demo : charge les données de démonstration de la maquette validée.

Idempotent : les données de référence sont créées ou mises à jour ; les commandes de
démo ne sont créées que si la base n'en contient aucune. Refusé hors développement (DEMO_COMMANDS_ALLOWED).

Les commandes de la maquette sont recalculées pour respecter les règles du CDC :
prix du canal (RG-04), suppléments d'options, frais de zone et livraison offerte
(RG-03), total (EF-07), enchaînement des statuts (§5.2) et horodatages.
"""

import datetime as dt
import os
import secrets

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.models import Role, User, Workstation
from apps.catalog.models import Category, Option, OptionGroup, Product, ProductPrice
from apps.continuity.models import Outage
from apps.core import demo_data as D
from apps.core.utils import service_date
from apps.customers.models import Address, Customer, CustomerPhone
from apps.delivery.models import CashSession, CourierProfile, Delivery, DeliveryAttempt
from apps.orders.models import (
    DailyCounter,
    Fulfillment,
    Order,
    OrderLine,
    OrderLineOption,
    OrderStatus,
    OrderStatusEvent,
)
from apps.payments.models import Payment, PaymentMethod, PaymentStatus
from apps.receipts.models import Receipt, ReceiptCounter
from apps.receipts.services import build_content as build_receipt_content
from apps.settings_app.models import (
    BusinessSettings,
    Channel,
    DeliveryMode,
    DeliveryZone,
    MessageTemplate,
    Neighborhood,
    OpeningHours,
    PriceList,
    Reason,
)

CHANNELS = [
    # code maquette, code, libellé, grille, plateforme, comptoir, mode par défaut
    ("telephone", "TELEPHONE", "Téléphone", PriceList.DIRECT, False, False, DeliveryMode.INTERNE),
    ("whatsapp", "WHATSAPP", "WhatsApp", PriceList.DIRECT, False, False, DeliveryMode.INTERNE),
    (
        "yango",
        "YANGO_FOOD",
        "Yango Food",
        PriceList.YANGO_FOOD,
        True,
        False,
        DeliveryMode.COURSIER_PLATEFORME,
    ),
    ("glovo", "GLOVO", "Glovo", PriceList.GLOVO, True, False, DeliveryMode.COURSIER_PLATEFORME),
    ("comptoir", "COMPTOIR", "Comptoir", PriceList.DIRECT, False, True, ""),
]
PRICE_KEYS = {"direct": PriceList.DIRECT, "yango": PriceList.YANGO_FOOD, "glovo": PriceList.GLOVO}
STATUS_MAP = {
    "brouillon": OrderStatus.BROUILLON,
    "validee": OrderStatus.VALIDEE,
    "en_preparation": OrderStatus.EN_PREPARATION,
    "prete": OrderStatus.PRETE,
    "partie": OrderStatus.EN_LIVRAISON,
    "livree": OrderStatus.LIVREE,
    "echec": OrderStatus.ECHEC,
    "annulee": OrderStatus.ANNULEE,
}
PAYMENT_MAP = {
    "wave": PaymentMethod.WAVE,
    "orange_money": PaymentMethod.ORANGE_MONEY,
    "mtn_momo": PaymentMethod.MTN_MOMO,
    "moov": PaymentMethod.MOOV,
    "carte": PaymentMethod.CARTE,
    "especes": PaymentMethod.ESPECES,
    "plateforme": PaymentMethod.PLATEFORME,
}
S = OrderStatus
CHAIN_HOME = [S.BROUILLON, S.VALIDEE, S.EN_PREPARATION, S.PRETE, S.EN_LIVRAISON, S.LIVREE]
CHAIN_HANDOVER = [
    S.BROUILLON,
    S.VALIDEE,
    S.EN_PREPARATION,
    S.PRETE,
    S.LIVREE,
]  # retrait, coursier plateforme
CHAIN_FAILED = [S.BROUILLON, S.VALIDEE, S.EN_PREPARATION, S.PRETE, S.EN_LIVRAISON, S.ECHEC]


class Command(BaseCommand):
    help = (
        "Charge les données de démonstration (catalogue, clients, utilisateurs, commandes du jour)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--no-orders", action="store_true", help="Données de référence seulement."
        )

    def handle(self, *args, **options):
        if not settings.DEMO_COMMANDS_ALLOWED:
            raise CommandError(
                "seed_demo est réservé au développement (comptes au PIN connu) : "
                "DEMO_COMMANDS_ALLOWED est désactivé."
            )
        with transaction.atomic():
            self.seed_reference_data()
            password = self.seed_users()
            self.seed_catalog()
            self.seed_customers()
            created = 0
            if not options["no_orders"] and not Order.objects.exists():
                created = self.seed_orders()
        self.stdout.write(
            self.style.SUCCESS(f"Données de démo chargées ({created} commandes créées).")
        )
        self.stdout.write(f"PIN démo : {D.DEMO_PIN} · PIN gérant : {D.DEMO_MANAGER_PIN}")
        if password:
            self.stdout.write(f"Mot de passe du gérant « akissi » : {password}")
        self.stdout.write("Code 2FA du gérant : manage.py demo_totp akissi")

    # ------------------------------------------------------------ référence
    def seed_reference_data(self) -> None:
        s = BusinessSettings.load()
        s.free_delivery_threshold = D.SETTINGS["seuil_livraison_offerte"]
        s.kitchen_alert_minutes = D.SETTINGS["alerte_cuisine_min"]
        s.standard_prep_minutes = D.SETTINGS["preparation_standard_min"]
        s.courier_cash_cap = D.SETTINGS["plafond_especes_livreur"]
        s.cash_cap_per_order = D.SETTINGS["plafond_especes_commande"]
        s.company_name, s.legal_name = D.COMPANY["nom"], D.COMPANY["raison_sociale"]
        s.address, s.phone = D.COMPANY["adresse"], D.COMPANY["telephone"]
        s.rccm, s.ncc = D.COMPANY["rccm"], D.COMPANY["ncc"]
        s.save()

        for i, (key, code, label, price_list, platform, counter, mode) in enumerate(CHANNELS):
            Channel.objects.update_or_create(
                code=code,
                defaults={
                    "label": label,
                    "price_list": price_list,
                    "is_platform": platform,
                    "is_counter": counter,
                    "default_delivery_mode": mode,
                    "color_key": key,
                    "sort_order": i,
                },
            )
        for i, (code, name, fee, travel) in enumerate(D.ZONES):
            zone, _ = DeliveryZone.objects.update_or_create(
                code=code,
                defaults={"name": name, "fee": fee, "travel_minutes": travel, "sort_order": i},
            )
            Neighborhood.objects.get_or_create(name=name, defaults={"zone": zone})
        DeliveryZone.objects.update_or_create(
            code="hors-zone",
            defaults={
                "name": "Hors zone",
                "fee": 0,
                "travel_minutes": 45,
                "served_internally": False,
                "is_out_of_zone": True,
                "sort_order": 99,
            },
        )
        for kind, labels in D.REASONS.items():
            for i, label in enumerate(labels):
                Reason.objects.update_or_create(
                    kind=kind,
                    code=slugify(label),
                    defaults={"label": label, "sort_order": i, "requires_note": label == "Autre"},
                )
        for weekday, is_open, start, end in D.OPENING_HOURS:
            OpeningHours.objects.update_or_create(
                weekday=weekday,
                defaults={
                    "is_open": is_open,
                    "opens_at": dt.time.fromisoformat(start),
                    "closes_at": dt.time.fromisoformat(end),
                },
            )
        for code, title, body in D.MESSAGES:
            MessageTemplate.objects.update_or_create(
                code=code, defaults={"title": title, "body": body}
            )
        for name, kind in [
            ("Caisse 1", "CAISSE"),
            ("Caisse 2", "CAISSE"),
            ("Cuisine", "CUISINE"),
            ("Mobile", "MOBILE"),
            ("Bureau", "BUREAU"),
        ]:
            Workstation.objects.update_or_create(name=name, defaults={"kind": kind})

    def seed_users(self) -> str:
        """Crée les comptes de la maquette. Renvoie le mot de passe du gérant s'il vient d'être défini."""
        password = ""
        for username, full_name, role, workstation, color, _locked in D.USERS:
            first, _, last = full_name.partition(" ")
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": last, "role": role, "color": color},
            )
            if created:
                user.set_pin(D.DEMO_MANAGER_PIN if role == Role.GERANT else D.DEMO_PIN)
                if role == Role.GERANT:
                    password = os.environ.get("DEMO_MANAGER_PASSWORD") or secrets.token_urlsafe(12)
                    user.set_password(password)
                else:
                    user.set_unusable_password()
                user.save()
            if role == Role.LIVREUR:
                CourierProfile.objects.get_or_create(user=user, defaults={"vehicle": workstation})
            if (
                role == Role.GERANT
                and not TOTPDevice.objects.filter(user=user, confirmed=True).exists()
            ):
                # 2FA de démo déjà activée : `manage.py demo_totp akissi` affiche le code du moment.
                TOTPDevice.objects.create(user=user, name="Démo", confirmed=True)
        return password

    def seed_catalog(self) -> None:
        categories = {}
        for i, (key, label, icon) in enumerate(D.CATEGORIES):
            categories[key], _ = Category.objects.update_or_create(
                name=label, defaults={"icon": icon, "sort_order": i}
            )
        groups = {}
        for i, (key, g) in enumerate(D.OPTION_GROUPS.items()):
            group, _ = OptionGroup.objects.update_or_create(
                name=g["name"], defaults={"sort_order": i}
            )
            groups[key] = group
            for j, (choice_key, label, delta) in enumerate(g["choices"]):
                Option.objects.update_or_create(
                    group=group,
                    name=label,
                    defaults={
                        "price_delta": delta,
                        "is_default": choice_key == g["default"],
                        "sort_order": j,
                    },
                )
        for i, p in enumerate(D.PRODUCTS):
            product, _ = Product.objects.update_or_create(
                name=p["name"],
                defaults={
                    "short_name": p["short"],
                    "category": categories[p["category"]],
                    "sort_order": i,
                    "is_available": p["available"],
                    "needs_preparation": p["needs_preparation"],
                },
            )
            product.option_groups.set([groups[k] for k in p["groups"]])
            for key, amount in p["prices"].items():
                ProductPrice.objects.update_or_create(
                    product=product, price_list=PRICE_KEYS[key], defaults={"amount": amount}
                )

    def seed_customers(self) -> None:
        for c in D.CUSTOMERS:
            if CustomerPhone.objects.filter(number=c["phones"][0]).exists():
                continue
            consent_at = (
                timezone.make_aware(dt.datetime.fromisoformat(c["consent"]).replace(hour=12))
                if c["consent"]
                else None
            )
            customer = Customer.objects.create(
                name=c["name"],
                marketing_consent=consent_at is not None,
                marketing_consent_at=consent_at,
            )
            for i, number in enumerate(c["phones"]):
                CustomerPhone.objects.create(customer=customer, number=number, is_primary=i == 0)
            zone = DeliveryZone.objects.get(code=c["zone"])
            neighborhood, _ = Neighborhood.objects.get_or_create(
                name=c["neighborhood"], defaults={"zone": zone}
            )
            Address.objects.create(
                customer=customer,
                label="Domicile",
                neighborhood=neighborhood,
                zone=zone,
                landmark=c["landmark"],
                is_default=True,
            )

    # -------------------------------------------------------------- commandes
    def seed_orders(self) -> int:
        now = timezone.now()
        bs = BusinessSettings.load()
        users = {u.get_full_name(): u for u in User.objects.all()}
        stations = {w.name: w for w in Workstation.objects.all()}
        channels = {key: Channel.objects.get(code=code) for key, code, *_ in CHANNELS}
        customers = {
            c["key"]: Customer.objects.get(phones__number=c["phones"][0]) for c in D.CUSTOMERS
        }
        products = {
            p["key"]: Product.objects.prefetch_related("prices", "option_groups__options").get(
                name=p["name"]
            )
            for p in D.PRODUCTS
        }
        option_names = {
            (D.OPTION_GROUPS[g]["name"], key): label
            for g in D.OPTION_GROUPS
            for key, label, _ in D.OPTION_GROUPS[g]["choices"]
        }
        group_keys = {g["name"]: key for key, g in D.OPTION_GROUPS.items()}
        manager = User.objects.filter(role=Role.GERANT).order_by("pk").first()
        assert manager is not None, "seed_users doit créer le gérant avant les commandes"
        reason = lambda kind, label: Reason.objects.get(kind=kind, code=slugify(label))  # noqa: E731
        outage = None
        receipt_count = 0

        for o in D.ORDERS:
            channel = channels[o["channel"]]
            customer = customers.get(o["customer"]) if o["customer"] else None
            address = customer.addresses.first() if customer else None
            final = STATUS_MAP[o["status"]]
            fulfillment = Fulfillment.RETRAIT if o["mode"] == "retrait" else Fulfillment.LIVRAISON
            handover = o["mode"] in ("retrait", "plateforme")
            chain = (
                CHAIN_FAILED if final == S.ECHEC else (CHAIN_HANDOVER if handover else CHAIN_HOME)
            )
            if final == S.ANNULEE:
                chain = [S.BROUILLON, S.VALIDEE, S.ANNULEE]
            chain = chain[: chain.index(final) + 1]

            # Horodatages : ceux de la maquette, les étapes manquantes sont interpolées (§5.2).
            known = {STATUS_MAP[s]: m for s, m, *_ in o["events"]}
            minutes = [known.get(st) for st in chain]
            for i, m in enumerate(minutes):
                if m is None:
                    prev = next(x for x in reversed(minutes[:i]) if x is not None)
                    nxt = next((x for x in minutes[i + 1 :] if x is not None), prev - 2)
                    minutes[i] = (prev + nxt) / 2
            at = {
                st: now - dt.timedelta(minutes=float(m or 0))
                for st, m in zip(chain, minutes, strict=True)
            }
            authors = {STATUS_MAP[s]: (users.get(a), stations.get(p)) for s, _, a, p in o["events"]}
            operator = authors[S.BROUILLON][0] or manager
            validated_at = at[S.VALIDEE]
            opened_at = validated_at - dt.timedelta(seconds=o["entry_seconds"])

            # Lignes au prix du canal + options (défauts pour les groupes non précisés)
            lines, items_total = [], 0
            for key, qty, chosen, note in o["lines"]:
                product = products[key]
                opts = []
                for group in product.option_groups.all():
                    wanted = chosen.get(group_keys[group.name])
                    name = option_names.get((group.name, wanted)) if wanted else None
                    opt = next(
                        (
                            x
                            for x in group.options.all()
                            if (x.name == name if name else x.is_default)
                        ),
                        None,
                    )
                    if opt:
                        opts.append(opt)
                unit = product.price_for(channel.price_list) or 0
                opts_total = sum(x.price_delta for x in opts)
                lines.append((product, qty, unit, opts_total, opts, note))
                items_total += qty * (unit + opts_total)

            zone = (
                address.zone
                if (address and fulfillment == Fulfillment.LIVRAISON and not channel.is_platform)
                else None
            )
            fee_waived = bool(
                zone and bs.free_delivery_threshold and items_total >= bs.free_delivery_threshold
            )
            fee = 0 if (not zone or fee_waived) else zone.fee
            discount = o["discount"]
            method, pay_status, pay_ref = o["payment"]
            paid = pay_status == "paye"
            day = service_date(validated_at)

            order = Order.objects.create(
                service_date=day,
                daily_number=o["number"],
                channel=channel,
                fulfillment=fulfillment,
                customer=customer,
                customer_name=customer.name if customer else "",
                customer_phone=customer.primary_phone if customer else "",
                address=address if zone else None,
                delivery_zone=zone,
                delivery_neighborhood=str(address.neighborhood) if zone and address else "",
                delivery_landmark=address.landmark if zone and address else "",
                status=final,
                items_total=items_total,
                delivery_fee=fee,
                delivery_fee_waived=fee_waived,
                discount_amount=discount,
                discount_reason=reason("DISCOUNT", o["discount_reason"]) if discount else None,
                discount_approved_by=manager if discount else None,
                total=items_total + fee - discount,
                payment_method=PAYMENT_MAP[method] if method else "",
                payment_status=PaymentStatus.PAYE if paid else PaymentStatus.A_PAYER,
                platform_reference=o["platform_ref"] or "",
                platform_time=now - dt.timedelta(minutes=o["platform_min_ago"])
                if o["platform_min_ago"]
                else None,
                estimated_minutes=bs.standard_prep_minutes + (zone.travel_minutes if zone else 0),
                note=o["note"],
                is_reentered=o["reentered"],
                declared_at=validated_at if o["reentered"] else None,
                outage=(
                    outage := outage
                    or Outage.objects.create(
                        started_at=validated_at - dt.timedelta(minutes=20),
                        ended_at=validated_at + dt.timedelta(minutes=5),
                        cause="Coupure internet (démo)",
                        reported_by=manager,
                    )
                )
                if o["reentered"]
                else None,
                created_by=operator,
                validated_by=operator,
                workstation=authors[S.BROUILLON][1],
                opened_at=opened_at,
                validated_at=validated_at,
                prep_started_at=at.get(S.EN_PREPARATION),
                ready_at=at.get(S.PRETE),
                departed_at=at.get(S.EN_LIVRAISON),
                delivered_at=at.get(S.LIVREE),
                cancelled_at=at.get(S.ANNULEE),
                cancellation_reason=reason("CANCELLATION", "Client a annulé")
                if final == S.ANNULEE
                else None,
                cancelled_by=operator if final == S.ANNULEE else None,
            )
            for pos, (product, qty, unit, opts_total, opts, note) in enumerate(lines):
                line = OrderLine.objects.create(
                    order=order,
                    product=product,
                    product_name=product.kitchen_name,
                    quantity=qty,
                    unit_price=unit,
                    options_unit_total=opts_total,
                    line_total=qty * (unit + opts_total),
                    note=note,
                    position=pos,
                )
                OrderLineOption.objects.bulk_create(
                    OrderLineOption(
                        line=line,
                        option=x,
                        group_name=x.group.name,
                        option_name=x.name,
                        price_delta=x.price_delta,
                    )
                    for x in opts
                )

            # Historique des statuts
            previous = ""
            for st in chain:
                actor, station = authors.get(st, (None, None))
                when = opened_at if st == S.BROUILLON else at[st]
                OrderStatusEvent.objects.create(
                    order=order,
                    from_status=previous,
                    to_status=st,
                    at=when,
                    actor=actor or operator,
                    workstation=station,
                    reason=order.cancellation_reason if st == S.ANNULEE else None,
                )
                previous = st

            # Livraison : mode, livreur, tentative
            courier = users.get(o["courier"]) if o["courier"] else None
            if fulfillment == Fulfillment.LIVRAISON and order.ready_at:
                mode = (
                    DeliveryMode.COURSIER_PLATEFORME
                    if channel.is_platform
                    else DeliveryMode.INTERNE
                )
                delivery = Delivery.objects.create(
                    order=order,
                    mode=mode,
                    courier=courier if mode == DeliveryMode.INTERNE else None,
                    assigned_at=order.ready_at,
                    assigned_by=operator,
                )
                if order.departed_at:
                    outcome = {S.LIVREE: "LIVREE", S.ECHEC: "ECHEC"}.get(final, "EN_COURS")
                    DeliveryAttempt.objects.create(
                        delivery=delivery,
                        number=1,
                        courier=courier,
                        departed_at=order.departed_at,
                        ended_at=at.get(S.LIVREE) or at.get(S.ECHEC),
                        outcome=outcome,
                        failure_reason=reason("DELIVERY_FAILURE", "Client injoignable")
                        if final == S.ECHEC
                        else None,
                    )

            # Encaissement et justificatif
            if paid:
                cash_by_courier = method == "especes" and courier is not None
                session = None
                if cash_by_courier:
                    session, _ = CashSession.objects.get_or_create(
                        courier=courier,
                        status=CashSession.Status.OUVERTE,
                        defaults={"opened_at": now - dt.timedelta(hours=4)},
                    )
                    session.expected_amount += order.total
                    session.save()
                Payment.objects.create(
                    order=order,
                    method=PAYMENT_MAP[method],
                    amount=order.total,
                    reference=pay_ref or "",
                    received_at=(order.delivered_at or validated_at)
                    if cash_by_courier
                    else validated_at,
                    received_by=operator,
                    collected_by_courier=courier if cash_by_courier else None,
                    cash_session=session,
                )
                receipt_count += 1
                issued = order.delivered_at or validated_at
                Receipt.objects.create(
                    order=order,
                    year=issued.year,
                    number=receipt_count,
                    issued_at=issued,
                    expires_at=issued + dt.timedelta(days=bs.receipt_link_days),
                    content=build_receipt_content(order),
                    fiscal_type=Receipt.FiscalType.FNE if o["fiscal"] else "",
                    fiscal_number=o["fiscal"] or "",
                    fiscal_recorded_at=issued if o["fiscal"] else None,
                    fiscal_recorded_by=operator if o["fiscal"] else None,
                )

        # Compteurs alignés sur les numéros créés (le prochain numéro continue la série)
        for day in Order.objects.values_list("service_date", flat=True).distinct():
            last = (
                Order.objects.filter(service_date=day)
                .order_by("-daily_number")
                .values_list("daily_number", flat=True)[0]
            )
            DailyCounter.objects.update_or_create(service_date=day, defaults={"last_number": last})
        if receipt_count:
            ReceiptCounter.objects.update_or_create(
                year=now.year, defaults={"last_number": receipt_count}
            )
        for customer in Customer.objects.all():
            latest = customer.orders.exclude(status=S.ANNULEE).order_by("-validated_at").first()
            if latest:
                customer.last_order_at = latest.validated_at
                customer.save(update_fields=["last_order_at"])
        return len(D.ORDERS)
