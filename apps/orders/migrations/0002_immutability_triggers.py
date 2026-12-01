"""Triggers PostgreSQL : horodatages non modifiables (EF-39), historique append-only,
commandes jamais supprimées (traçabilité, RG-09). Erreur SQLSTATE 23000 → IntegrityError."""

from django.db import migrations

TIMESTAMPS = ["validated_at", "prep_started_at", "ready_at", "departed_at", "delivered_at", "cancelled_at"]
changed = " OR ".join(
    f"(OLD.{c} IS NOT NULL AND NEW.{c} IS DISTINCT FROM OLD.{c})" for c in TIMESTAMPS
)

SQL = f"""
CREATE OR REPLACE FUNCTION orders_order_guard() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'Une commande ne se supprime pas : annulez-la avec un motif.'
      USING ERRCODE = '23000';
  END IF;
  IF NEW.opened_at IS DISTINCT FROM OLD.opened_at OR {changed} THEN
    RAISE EXCEPTION 'Horodatage de commande non modifiable (EF-39).' USING ERRCODE = '23000';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER orders_order_guard
BEFORE UPDATE OR DELETE ON orders_order
FOR EACH ROW EXECUTE FUNCTION orders_order_guard();

CREATE OR REPLACE FUNCTION orders_event_append_only() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'Historique des statuts non modifiable (EF-39).' USING ERRCODE = '23000';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER orders_event_append_only
BEFORE UPDATE OR DELETE ON orders_orderstatusevent
FOR EACH ROW EXECUTE FUNCTION orders_event_append_only();
"""

REVERSE = """
DROP TRIGGER IF EXISTS orders_event_append_only ON orders_orderstatusevent;
DROP FUNCTION IF EXISTS orders_event_append_only();
DROP TRIGGER IF EXISTS orders_order_guard ON orders_order;
DROP FUNCTION IF EXISTS orders_order_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("orders", "0001_initial")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
