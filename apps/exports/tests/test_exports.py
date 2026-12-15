"""Exports CSV / Excel en 1 clic (EF-58, T-07)."""

import csv
import io

import pytest
from django.core.management import call_command
from django.urls import reverse
from openpyxl import load_workbook

from apps.audit.models import AuditAction, AuditLog
from apps.exports.services import DATASETS

pytestmark = pytest.mark.django_db


@pytest.fixture
def demo(db):
    call_command("seed_demo", verbosity=0)


@pytest.mark.parametrize("dataset", list(DATASETS))
def test_csv_export_of_each_dataset(login_as, manager, demo, dataset):
    response = login_as(manager).get(
        reverse("exports:download", args=[dataset, "csv"]), {"periode": "tout"}
    )
    assert response.status_code == 200
    assert f"tasty-roasty_{dataset}" in response["Content-Disposition"]
    rows = list(csv.reader(io.StringIO(b"".join(response.streaming_content).decode("utf-8-sig"))))
    assert rows[0] == DATASETS[dataset].header
    assert len(rows) > 1


@pytest.mark.parametrize("dataset", list(DATASETS))
def test_excel_export_of_each_dataset(login_as, manager, demo, dataset):
    response = login_as(manager).get(
        reverse("exports:download", args=[dataset, "xlsx"]), {"periode": "tout"}
    )
    sheet = load_workbook(io.BytesIO(response.content)).active
    rows = list(sheet.iter_rows(values_only=True))
    assert list(rows[0]) == DATASETS[dataset].header
    assert len(rows) > 1


def test_orders_export_matches_database(login_as, manager, demo):
    from apps.orders.models import Order

    response = login_as(manager).get(
        reverse("exports:download", args=["commandes", "csv"]), {"periode": "tout"}
    )
    rows = list(
        csv.DictReader(io.StringIO(b"".join(response.streaming_content).decode("utf-8-sig")))
    )
    assert len(rows) == Order.objects.count() == 18
    assert sum(int(r["Total"]) for r in rows) == sum(Order.objects.values_list("total", flat=True))


def test_export_is_audited_and_listed(login_as, manager, demo):
    client = login_as(manager)
    client.get(reverse("exports:download", args=["clients", "xlsx"]))
    entry = AuditLog.objects.get(action=AuditAction.EXPORT)
    assert entry.actor == manager
    assert "Clients" in entry.target_repr
    assert "Clients · Excel" in client.get(reverse("exports:index")).content.decode()


def test_unknown_dataset_or_format_is_404(login_as, manager):
    client = login_as(manager)
    assert client.get(reverse("exports:download", args=["secrets", "csv"])).status_code == 404
    assert client.get(reverse("exports:download", args=["clients", "pdf"])).status_code == 404


def test_operator_cannot_export(login_as, operator):
    assert (
        login_as(operator).get(reverse("exports:download", args=["clients", "csv"])).status_code
        == 403
    )


FORMULA = '=HYPERLINK("http://exemple.invalid","Ouvrir")'


def test_csv_export_neutralizes_formulas(login_as, manager, demo):
    """Un nom saisi comme une formule ne s'exécute pas à l'ouverture de l'export."""
    from apps.customers.models import Customer
    from apps.exports.services import csv_safe

    Customer.objects.filter(pk=Customer.objects.first().pk).update(name=FORMULA)
    response = login_as(manager).get(reverse("exports:download", args=["clients", "csv"]))
    content = b"".join(response.streaming_content).decode("utf-8-sig")
    assert "'" + FORMULA.replace('"', '""') in content
    assert csv_safe("+225 07") == "'+225 07"
    assert csv_safe("-1") == "'-1"
    assert csv_safe(-1500) == -1500  # les montants restent des nombres
    assert csv_safe("Aya") == "Aya"


def test_excel_export_keeps_formulas_as_text(login_as, manager, demo):
    import zipfile

    from apps.customers.models import Customer

    Customer.objects.filter(pk=Customer.objects.first().pk).update(name=FORMULA)
    response = login_as(manager).get(reverse("exports:download", args=["clients", "xlsx"]))
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        sheet_xml = archive.read("xl/worksheets/sheet1.xml").decode()
    assert "<f>" not in sheet_xml  # aucune cellule formule
    values = [c.value for row in load_workbook(io.BytesIO(response.content)).active for c in row]
    assert FORMULA in values
