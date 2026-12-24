"""Quellen der Rezepte: Filter-Chips der Liste und Import eigener Rezepte (0.8.0 Schritt C4)."""

import json
import re
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from factories import make_recipe
from modules.importers.service import import_document
from modules.recipes.models import CHEFKOCH_SOURCE, MANUAL_SOURCE
from modules.recipes.service import find_recipe_by_source

EXAMPLE = Path(__file__).parents[3] / "docs" / "beispiele" / "eigene_rezepte.json"


def _chips(page: str) -> list[tuple[str, str]]:
    """Quellen-Chips als (Schlüssel, Beschriftung)."""
    return re.findall(r'<button [^>]*data-source="([^"]*)">([^<]*)</button>', page)


def test_list_offers_used_sources_in_fixed_order(
    ingress_client: TestClient, session: Session
) -> None:
    make_recipe(session, title="Aus dem Buch").source = "Omas Kochbuch"
    make_recipe(session, title="Spätzle").source = CHEFKOCH_SOURCE
    make_recipe(session, title="Linsen-Dal")
    session.commit()

    page = ingress_client.get("/recipes").text

    assert _chips(page) == [
        ("manual", "Eigene"),
        ("chefkoch", "Chefkoch"),
        ("Omas Kochbuch", "Omas Kochbuch"),
    ]
    row = re.search(r'<li data-title="spätzle"(.*?)>', page, flags=re.DOTALL)
    assert row is not None
    assert 'data-source="chefkoch"' in row[1]


def test_single_source_needs_no_chips(ingress_client: TestClient, session: Session) -> None:
    make_recipe(session, title="Linsen-Dal")
    session.commit()

    assert _chips(ingress_client.get("/recipes").text) == []


def test_detail_names_source(ingress_client: TestClient, session: Session) -> None:
    recipe = make_recipe(session, title="Spätzle")
    recipe.source = CHEFKOCH_SOURCE
    session.commit()

    assert "· Chefkoch</span>" in ingress_client.get(f"/recipes/{recipe.id}").text


def test_documented_example_imports_as_own_recipes(session: Session) -> None:
    document = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    first = import_document(session, document)
    second = import_document(session, document)

    assert (first.created, second.created, second.updated) == (2, 0, 2)
    soup = find_recipe_by_source(session, MANUAL_SOURCE, "omas-linsensuppe")
    cake = find_recipe_by_source(session, MANUAL_SOURCE, "apfelkuchen-springform")
    assert soup is not None and cake is not None
    assert soup.source_label == "Eigene"
    assert soup.servings == 4
    assert [(i.name, i.quantity, i.unit) for i in soup.ingredients] == [
        ("Tellerlinsen", 250, "g"),
        ("Karotten", 2, "Stück"),
        ("Zwiebel", 1, "Stück"),
        ("Rapsöl", 1, "EL"),
        ("Gemüsebrühe", 1, "l"),
        ("Salz", None, None),
    ]
    assert (soup.instructions or "").startswith("## Vorbereiten\nKarotten")
    assert cake.springform_cm == 26
