"""Einteilung der BLS-Einträge in der CSV (Spalte `kind`, Regeln in tools/bls_kinds.py)."""

import csv
from pathlib import Path

import pytest

CSV_PATH = Path(__file__).resolve().parents[1] / "data" / "bls_4_0.csv"
KINDS = {"ingredient", "product", "prepared", "component", "dish"}


@pytest.fixture(scope="module")
def kinds() -> dict[str, str]:
    with CSV_PATH.open(encoding="utf-8", newline="") as file:
        return {row["bls_code"]: row["kind"] for row in csv.DictReader(file)}


def test_every_entry_has_a_kind(kinds: dict[str, str]) -> None:
    assert len(kinds) == 7140
    assert set(kinds.values()) == KINDS


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        ("C133000", "ingredient"),  # Hafer Flocken
        ("R160000", "ingredient"),  # Tomatenmark
        ("D710200", "ingredient"),  # Löffelbiskuits
        ("D431100", "product"),  # Marmorkuchen
        ("U990400", "product"),  # Sauce Hollandaise, Konserve
        ("E107122", "prepared"),  # Hühnerei pochiert
        ("X553912", "prepared"),  # Paprika gedünstet
        ("Y740162", "prepared"),  # Eier gekocht
        ("X320243", "component"),  # Bechamelsauce
        ("X730033", "dish"),  # Lasagne al forno
        ("X891133", "dish"),  # Nasi Goreng
        ("Y036122", "dish"),  # Frikadellen gebraten
    ],
)
def test_kind_of_typical_entries(kinds: dict[str, str], code: str, kind: str) -> None:
    assert kinds[code] == kind
