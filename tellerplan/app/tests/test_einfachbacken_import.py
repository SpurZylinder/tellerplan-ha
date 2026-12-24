"""Import von Einfach Backen per Link, auch als Liste (0.8.0 Schritt C2).

Den gemeinsamen Ablauf (Drosselung, Grenze je Lauf) prüft `test_chefkoch_import.py`.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_einfachbacken_page import recipe_page

import web.pages.imports as imports_page
from einfachbacken import EinfachBackenError, EinfachBackenRecipeMissingError
from modules.recipes.models import EINFACHBACKEN_SOURCE, Recipe
from modules.recipes.service import find_recipe_by_source

LINK = "https://www.einfachbacken.de/rezepte/{}"


class FakePages:
    """Einfach Backen ohne Netzwerk: Seiten je Slug; fehlende antworten mit 404."""

    def __init__(self) -> None:
        self.pages: dict[str, str] = {}
        self.requests: list[str] = []
        self.unreachable = False

    def recipe_page(self, slug: str) -> str:
        self.requests.append(slug)
        if self.unreachable:
            raise EinfachBackenError("Einfach Backen ist gerade nicht erreichbar.")
        if slug not in self.pages:
            raise EinfachBackenRecipeMissingError("Rezept bei Einfach Backen nicht gefunden (404).")
        return self.pages[slug]


@pytest.fixture
def pages(monkeypatch: pytest.MonkeyPatch) -> FakePages:
    fake = FakePages()
    monkeypatch.setattr(imports_page, "einfachbacken_client", lambda: fake)
    monkeypatch.setattr("web.recipe_import.REQUEST_DELAY_SECONDS", 0)
    return fake


def _post(client: TestClient, *lines: str) -> str:
    return client.post("/settings/import/einfachbacken", data={"links": "\n".join(lines)}).text


def _recipe(session: Session, slug: str) -> Recipe:
    session.expire_all()
    recipe = find_recipe_by_source(session, EINFACHBACKEN_SOURCE, slug)
    assert recipe is not None
    return recipe


def test_imports_recipe_with_steps_form_and_reference(
    ingress_client: TestClient, session: Session, pages: FakePages
) -> None:
    pages.pages["kuchen"] = recipe_page()

    text = _post(ingress_client, LINK.format("kuchen"), LINK.format("fehlt"), "unsinn")

    recipe = _recipe(session, "kuchen")
    assert "1 neu, 0 schon vorhanden, 1 übersprungen" in text
    assert f"/recipes/{recipe.id}" in text
    assert "nicht gefunden (404)" in text
    assert "unsinn" in text
    assert (recipe.servings, recipe.springform_cm) == (12, 26)
    assert recipe.instructions == "Springform (Ø 26 cm) fetten.\nTeig rühren und backen."
    assert [line.quantity for line in recipe.ingredients] == [3, 200, None]
    # Regel 2: Nährwerte der Quelle nur als Vergleich
    assert recipe.reference is not None
    assert recipe.reference.kcal == 232


@pytest.mark.parametrize(("recipe_yield", "servings"), [("1 Brot", 1), ("2 Stücke", 4)])
def test_only_portions_are_scaled_up(
    ingress_client: TestClient,
    session: Session,
    pages: FakePages,
    recipe_yield: str,
    servings: int,
) -> None:
    changes: dict[str, Any] = {"recipeYield": recipe_yield}
    pages.pages["gebaeck"] = recipe_page(tin=None, **changes)

    _post(ingress_client, LINK.format("gebaeck"))

    recipe = _recipe(session, "gebaeck")
    assert recipe.servings == servings
    assert ("Bei Einfach Backen für 2 Portionen" in (recipe.note or "")) is (servings == 4)


def test_second_import_neither_fetches_nor_changes(
    ingress_client: TestClient, session: Session, pages: FakePages
) -> None:
    pages.pages["kuchen"] = recipe_page()
    _post(ingress_client, LINK.format("kuchen"))
    _recipe(session, "kuchen").instructions = "Meine Fassung."
    session.commit()

    text = _post(ingress_client, LINK.format("kuchen"))

    assert "0 neu, 1 schon vorhanden" in text
    assert pages.requests == ["kuchen"]
    assert _recipe(session, "kuchen").instructions == "Meine Fassung."


def test_open_links_return_to_the_field(ingress_client: TestClient, pages: FakePages) -> None:
    pages.unreachable = True

    text = _post(ingress_client, LINK.format("torte-a"), LINK.format("torte-b"))

    assert "Einfach Backen ist gerade nicht erreichbar." in text
    assert f"{LINK.format('torte-a')}\n{LINK.format('torte-b')}</textarea>" in text
    assert text.count(LINK.format("torte-b")) == 1
