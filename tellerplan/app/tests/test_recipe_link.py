"""Seite „Rezept aus Link“ (0.8.0 Schritt C3)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_chefkoch_import import ID_A, FakeChefkoch, _api
from test_einfachbacken_import import FakePages
from test_einfachbacken_page import recipe_page as cake_page

import web.pages.imports as imports_page
from factories import FakeCalendar, recipe_page
from modules.importers.cookidoo_link import parse_link
from modules.importers.service import import_drafts
from modules.recipes.models import Recipe
from modules.recipes.service import create_placeholder, find_recipe_by_source

CHEFKOCH = f"https://www.chefkoch.de/rezepte/{ID_A}/Linsen-Dal.html"
CAKE = "https://www.einfachbacken.de/rezepte/kuchen"
COOKIDOO = "https://cookidoo.de/recipes/recipe/de-DE/r1"


@pytest.fixture
def chefkoch(monkeypatch: pytest.MonkeyPatch) -> FakeChefkoch:
    fake = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Linsen-Dal")})
    monkeypatch.setattr(imports_page, "chefkoch_client", lambda: fake)
    return fake


@pytest.fixture
def cakes(monkeypatch: pytest.MonkeyPatch) -> FakePages:
    fake = FakePages()
    fake.pages["kuchen"] = cake_page()
    monkeypatch.setattr(imports_page, "einfachbacken_client", lambda: fake)
    return fake


@pytest.fixture
def cookidoo(monkeypatch: pytest.MonkeyPatch) -> FakeCalendar:
    fake = FakeCalendar()
    fake.pages["r1"] = recipe_page("Linsensuppe", ["200 g Linsen"], recipe_yield="2 Portionen")
    fake.steps["r1"] = [("", ["Linsen kochen."])]
    monkeypatch.setattr(imports_page, "cookidoo_account", lambda settings: fake)
    return fake


def _open(client: TestClient, link: str) -> str:
    """Schickt den Link ab und liefert die Adresse, zu der es danach geht."""
    response = client.post("/recipes/from-link", data={"link": link}, follow_redirects=False)
    assert response.status_code == 303, response.text
    return response.headers["location"]


def _recipe(session: Session, source: str, source_id: str) -> Recipe:
    session.expire_all()
    recipe = find_recipe_by_source(session, source, source_id)
    assert recipe is not None
    return recipe


def test_list_links_to_the_page(ingress_client: TestClient) -> None:
    assert "/recipes/from-link" in ingress_client.get("/recipes").text
    assert 'name="link"' in ingress_client.get("/recipes/from-link").text


def test_chefkoch_link_opens_the_new_recipe(
    ingress_client: TestClient, session: Session, chefkoch: FakeChefkoch
) -> None:
    location = _open(ingress_client, f"  {CHEFKOCH}?utm=x ")

    recipe = _recipe(session, "chefkoch", ID_A)
    assert location.endswith(f"/recipes/{recipe.id}")
    assert recipe.category == "Hauptgericht"


def test_einfachbacken_link_opens_the_new_recipe(
    ingress_client: TestClient, session: Session, cakes: FakePages
) -> None:
    location = _open(ingress_client, CAKE)

    recipe = _recipe(session, "einfachbacken", "kuchen")
    assert location.endswith(f"/recipes/{recipe.id}")
    assert recipe.springform_cm == 26


def test_cookidoo_link_brings_steps_and_keeps_servings(
    ingress_client: TestClient, session: Session, cookidoo: FakeCalendar
) -> None:
    location = _open(ingress_client, f"{COOKIDOO}?teaser=1")

    recipe = _recipe(session, "cookidoo", "r1")
    assert location.endswith(f"/recipes/{recipe.id}")
    assert (recipe.servings, recipe.category, recipe.source_url) == (2, None, COOKIDOO)
    assert recipe.instructions == "Linsen kochen."


def test_cookidoo_without_steps_is_still_imported(
    ingress_client: TestClient, session: Session, cookidoo: FakeCalendar
) -> None:
    cookidoo.steps_unreachable = True

    _open(ingress_client, COOKIDOO)

    assert _recipe(session, "cookidoo", "r1").instructions is None


def test_known_recipe_is_only_opened(
    ingress_client: TestClient, session: Session, chefkoch: FakeChefkoch
) -> None:
    first = _open(ingress_client, CHEFKOCH)
    _recipe(session, "chefkoch", ID_A).instructions = "Meine Fassung."
    session.commit()

    assert _open(ingress_client, CHEFKOCH) == first

    assert chefkoch.requests == [ID_A]
    assert _recipe(session, "chefkoch", ID_A).instructions == "Meine Fassung."
    assert session.scalar(select(func.count()).select_from(Recipe)) == 1


def test_double_submit_opens_the_recipe_of_the_other_request(
    ingress_client: TestClient,
    session: Session,
    chefkoch: FakeChefkoch,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fetch = chefkoch.recipe

    def other_request_is_faster(recipe_id: str) -> dict[str, Any]:
        import_drafts(session, "chefkoch", [{"source_id": recipe_id, "title": "Linsen-Dal"}])
        session.commit()
        return fetch(recipe_id)

    monkeypatch.setattr(chefkoch, "recipe", other_request_is_faster)

    location = _open(ingress_client, CHEFKOCH)

    assert location.endswith(f"/recipes/{_recipe(session, 'chefkoch', ID_A).id}")
    assert session.scalar(select(func.count()).select_from(Recipe)) == 1


def test_placeholder_is_filled(
    ingress_client: TestClient, session: Session, cookidoo: FakeCalendar
) -> None:
    placeholder = create_placeholder(session, "r1", "Linsensuppe", COOKIDOO)
    session.commit()

    location = _open(ingress_client, COOKIDOO)

    assert location.endswith(f"/recipes/{placeholder.id}")
    assert not _recipe(session, "cookidoo", "r1").is_placeholder


def test_placeholder_with_other_title_shows_the_reason(
    ingress_client: TestClient, session: Session, cookidoo: FakeCalendar
) -> None:
    create_placeholder(session, "r1", "Etwas anderes", COOKIDOO)
    session.commit()

    page = ingress_client.post("/recipes/from-link", data={"link": COOKIDOO}).text

    assert "Titel passt nicht" in page


@pytest.mark.parametrize(
    "link", ["", "unsinn", "https://example.org/rezepte/1", "https://www.chefkoch.de/magazin"]
)
def test_unknown_link_is_explained_and_kept(
    ingress_client: TestClient, session: Session, link: str
) -> None:
    page = ingress_client.post("/recipes/from-link", data={"link": link}).text

    assert "kein Link auf ein Rezept von Cookidoo, Chefkoch oder Einfach Backen" in page
    assert f'value="{link}"' in page
    assert session.scalar(select(func.count()).select_from(Recipe)) == 0


def test_missing_and_unreachable_show_the_reason(
    ingress_client: TestClient, cakes: FakePages, cookidoo: FakeCalendar
) -> None:
    missing = ingress_client.post("/recipes/from-link", data={"link": f"{CAKE}-weg"}).text
    assert "nicht gefunden (404)" in missing

    cookidoo.unreachable = True
    unreachable = ingress_client.post("/recipes/from-link", data={"link": COOKIDOO}).text
    assert "gerade nicht erreichbar" in unreachable


@pytest.mark.parametrize(
    ("link", "url"),
    [
        (COOKIDOO, COOKIDOO),
        ("http://www.cookidoo.de/recipes/recipe/de-DE/r1/#x", COOKIDOO),
        (
            "https://cookidoo.co.uk/recipes/recipe/en-GB/r1",
            "https://cookidoo.co.uk/recipes/recipe/en-GB/r1",
        ),
    ],
)
def test_cookidoo_link(link: str, url: str) -> None:
    assert parse_link(link) == ("r1", url)


@pytest.mark.parametrize(
    "link",
    [
        "r1",
        "https://cookidoo.de/created-recipes/de-DE/01ABC",
        "https://cookidoo.de.evil.example/recipes/recipe/de-DE/r1",
        "https://cookidoo.evil.example/recipes/recipe/de-DE/r1",
        "ftp://cookidoo.de/recipes/recipe/de-DE/r1",
        "https://cookidoo.de/recipes/recipe/de-DE/r1/../r2",
        "https://[kaputt/recipes/recipe/de-DE/r1",
    ],
)
def test_other_cookidoo_links_are_rejected(link: str) -> None:
    assert parse_link(link) is None
