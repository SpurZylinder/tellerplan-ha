"""BLS auf Zutaten reduzieren

Revision: 0023
Vorgänger: 0022
Erstellt: 2026-12-24

Datenmigration: entfernt BLS-Lebensmittel, die laut Spalte `kind` in data/bls_4_0.csv keine
Zutat sind (nur gegart, Grundrezept, Gericht, Fertigprodukt). Es bleibt alles, was schon
genutzt wird (Rezept, Tagebuch, Grundzutat) oder eigene Angaben trägt (Einheit, Kurzname,
Barcode, Packung, Hersteller, REWE-Nummer).

Bewusst ohne App-Code (Modelle können sich später ändern). Tests können die Migration über
config.attributes["skip_data_migrations"] überspringen.
"""

import csv
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CSV_PATH = Path(__file__).resolve().parents[2] / "data" / "bls_4_0.csv"
KEPT_KIND = "ingredient"

DELETE_UNUSED = sa.text(
    """
    DELETE FROM food
    WHERE source = 'bls' AND source_id = :code
      AND shopping_name IS NULL AND brand IS NULL AND barcode IS NULL
      AND package IS NULL AND rewe_id IS NULL
      AND NOT EXISTS (SELECT 1 FROM food_unit WHERE food_id = food.id)
      AND NOT EXISTS (SELECT 1 FROM recipe_ingredient WHERE food_id = food.id)
      AND NOT EXISTS (SELECT 1 FROM diary_entry WHERE food_id = food.id)
      AND NOT EXISTS (SELECT 1 FROM base_ingredient WHERE default_food_id = food.id)
      AND NOT EXISTS (SELECT 1 FROM base_ingredient_food WHERE food_id = food.id)
    """
)


def _skip() -> bool:
    return bool(op.get_context().config.attributes.get("skip_data_migrations"))


def _removable_codes() -> list[dict[str, str]]:
    with CSV_PATH.open(encoding="utf-8", newline="") as file:
        return [
            {"code": row["bls_code"]} for row in csv.DictReader(file) if row["kind"] != KEPT_KIND
        ]


def upgrade() -> None:
    if _skip():
        return
    op.get_bind().execute(DELETE_UNUSED, _removable_codes())


def downgrade() -> None:
    """Holt nichts zurück; dafür gibt es die Sicherung vor der Migration."""
