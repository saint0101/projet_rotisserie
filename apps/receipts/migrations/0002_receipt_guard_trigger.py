"""Justificatifs : jamais supprimés, numéro et contenu figés (RG-09).
Restent modifiables : PDF, rattachement RNE/FNE, date d'envoi WhatsApp, validité du lien."""

from django.db import migrations

FROZEN = ["order_id", "year", "number", "issued_at", "token", "content"]
changed = " OR ".join(f"NEW.{c} IS DISTINCT FROM OLD.{c}" for c in FROZEN)

SQL = f"""
CREATE OR REPLACE FUNCTION receipts_receipt_guard() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'Un justificatif ne se supprime pas (RG-09).' USING ERRCODE = '23000';
  END IF;
  IF {changed} THEN
    RAISE EXCEPTION 'Numéro et contenu du justificatif non modifiables (RG-09).' USING ERRCODE = '23000';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER receipts_receipt_guard
BEFORE UPDATE OR DELETE ON receipts_receipt
FOR EACH ROW EXECUTE FUNCTION receipts_receipt_guard();
"""

REVERSE = """
DROP TRIGGER IF EXISTS receipts_receipt_guard ON receipts_receipt;
DROP FUNCTION IF EXISTS receipts_receipt_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("receipts", "0001_initial")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
