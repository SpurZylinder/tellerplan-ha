"""Import von Chefkoch-Rezepten per Link oder ID, auch als Liste (0.8.0 Schritt C1)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_chefkoch_recipe import CATEGORIES, api_recipe

import web.pages.imports as imports_page
from chefkoch import ChefkochError, ChefkochRecipeMissingError
from factories import make_food
from modules.importers.chefkoch_recipe import parse_list
from modules.importers.service import import_drafts
from modules.recipes.matching import create_base, link_name
from modules.recipes.models import CHEFKOCH_SOURCE
from modules.recipes.service import find_recipe_by_source, rescale_springform, summarize
from settings import Settings
from web.chefkoch_import import chefkoch_source
from web.recipe_import import MAX_REQUESTS_PER_RUN, REQUEST_DELAY_SECONDS, import_recipes

ID_A = "1000000000000001"
ID_B = "1000000000000002"
ID_C = "1000000000000003"


class FakeChefkoch:
    """Chefkoch-API ohne Netzwerk: Antworten je ID; fehlende antworten mit 404."""

    def __init__(self, **recipes: dict[str, Any]) -> None:
        self.recipes = {key.removeprefix("r"): value for key, value in recipes.items()}
        self.requests: list[str] = []
        self.unreachable_at: str | None = None

    def recipe(self, recipe_id: str) -> dict[str, Any]:
        self.requests.append(recipe_id)
        if recipe_id == self.unreachable_at:
            raise ChefkochError("Chefkoch ist gerade nicht erreichbar.")
        if recipe_id not in self.recipes:
            raise ChefkochRecipeMissingError("Rezept bei Chefkoch nicht gefunden (404).")
        return self.recipes[recipe_id]


def _api(recipe_id: str, title: str, **changes: Any) -> dict[str, Any]:
    return api_recipe(id=recipe_id, title=title, siteUrl=None, **changes)


MIN_SERVINGS = 4


def _run(
    session: Session, client: FakeChefkoch, text: str, sleeps: list[float] | None = None
) -> Any:
    pauses = sleeps if sleeps is not None else []
    recipes = parse_list(text)
    source = chefkoch_source(client, CATEGORIES)
    return import_recipes(session, source, recipes, MIN_SERVINGS, sleep=pauses.append)


def test_imports_new_recipes_with_steps_and_category(session: Session) -> None:
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Linsen-Dal")})

    result = _run(session, client, f"https://www.chefkoch.de/rezepte/{ID_A}/Linsen-Dal.html")

    [created] = result.created
    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    assert created.recipe_id == recipe.id
    assert recipe.title == "Linsen-Dal"
    assert recipe.servings == 4
    assert recipe.category == "Hauptgericht"
    assert recipe.source_url == f"https://www.chefkoch.de/rezepte/{ID_A}"
    assert recipe.instructions == "Zwiebel würfeln.\nLinsen kochen.\nMit Reis servieren."
    assert [line.name for line in recipe.ingredients][:2] == ["Linsen", "Zwiebel"]
    # Regel 2: Nährwerte der Quelle nur als Vergleich
    assert recipe.reference is not None
    assert recipe.reference.kcal == 520
    assert result.imported is not None
    assert result.imported.lines == 6


def test_springform_is_taken_over(session: Session) -> None:
    sizes = [{"id": "springform", "size": "SF-26"}]
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Käsekuchen", applianceSizes=sizes)})

    _run(session, client, ID_A)

    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    assert recipe.springform_cm == 26


def test_known_recipe_is_not_fetched_and_stays_unchanged(session: Session) -> None:
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Linsen-Dal")})
    _run(session, client, ID_A)
    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    recipe.instructions = "Beim Kochen überarbeitet."
    client.requests.clear()

    result = _run(session, client, ID_A)

    assert client.requests == []
    assert [item.recipe_id for item in result.existing] == [recipe.id]
    assert result.created == []
    assert recipe.instructions == "Beim Kochen überarbeitet."


def test_missing_and_plus_recipes_are_skipped(session: Session) -> None:
    client = FakeChefkoch(
        **{f"r{ID_A}": _api(ID_A, "Gulasch", isPlus=True), f"r{ID_C}": _api(ID_C, "Dal")}
    )

    result = _run(session, client, f"{ID_A}\n{ID_B}\n{ID_C}")

    assert [(item.source_id, item.reason) for item in result.skipped] == [
        (ID_A, "Chefkoch-Plus-Rezepte werden nicht importiert."),
        (ID_B, "Rezept bei Chefkoch nicht gefunden (404)."),
    ]
    assert [item.source_id for item in result.created] == [ID_C]
    assert find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A) is None


def test_unreachable_aborts_and_keeps_the_rest_open(session: Session) -> None:
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Dal"), f"r{ID_C}": _api(ID_C, "Curry")})
    client.unreachable_at = ID_B

    result = _run(session, client, f"{ID_A}\n{ID_B}\n{ID_C}")

    assert result.error == "Chefkoch ist gerade nicht erreichbar."
    assert result.remaining == [ID_B, ID_C]
    assert client.requests == [ID_A, ID_B]
    # Was vor dem Ausfall kam, ist importiert
    assert [item.source_id for item in result.created] == [ID_A]


def test_requests_are_throttled_and_limited(session: Session) -> None:
    ids = [str(1000000000000100 + n) for n in range(MAX_REQUESTS_PER_RUN + 3)]
    client = FakeChefkoch(**{f"r{i}": _api(i, f"Rezept {i}") for i in ids})
    sleeps: list[float] = []

    result = _run(session, client, "\n".join(ids), sleeps)

    assert len(client.requests) == MAX_REQUESTS_PER_RUN
    assert sleeps == [REQUEST_DELAY_SECONDS] * (MAX_REQUESTS_PER_RUN - 1)
    assert result.remaining == ids[MAX_REQUESTS_PER_RUN:]
    assert len(result.created) == MAX_REQUESTS_PER_RUN


def test_known_recipes_do_not_count_against_the_limit(session: Session) -> None:
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Dal"), f"r{ID_B}": _api(ID_B, "Curry")})
    _run(session, client, ID_A)
    sleeps: list[float] = []

    _run(session, client, f"{ID_A}\n{ID_B}", sleeps)

    assert sleeps == []


def test_invalid_lines_are_reported(session: Session) -> None:
    result = _run(session, FakeChefkoch(), "keine Ahnung\nhttps://example.com/x")

    assert result.invalid == ["keine Ahnung", "https://example.com/x"]
    assert result.created == []


def test_reimport_keeps_servings_of_rescaled_recipe(session: Session) -> None:
    """Befund aus S1: Ein erneuter Import setzte die Portionen auf die der Quelle zurück."""
    draft = {"source_id": ID_A, "title": "Käsekuchen", "servings": 12, "springform_cm": 26}
    draft["ingredients"] = ["500 g Quark"]
    import_drafts(session, CHEFKOCH_SOURCE, [draft])
    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    rescale_springform(session, recipe, 28)
    servings = recipe.servings

    import_drafts(session, CHEFKOCH_SOURCE, [draft])

    assert recipe.servings == pytest.approx(servings)
    assert recipe.servings != 12


def test_reimport_updates_servings_of_unscaled_recipe(session: Session) -> None:
    draft = {"source_id": ID_A, "title": "Dal", "servings": 2, "ingredients": ["1 Zwiebel"]}
    import_drafts(session, CHEFKOCH_SOURCE, [draft])

    import_drafts(session, CHEFKOCH_SOURCE, [{**draft, "servings": 4}])

    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    assert recipe.servings == 4


# Hochrechnen auf `import_min_servings` beim Anlegen


def test_new_recipe_with_fewer_servings_is_scaled_up(session: Session) -> None:
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Dal", servings=2)})

    result = _run(session, client, ID_A)

    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    assert recipe.servings == 4
    # 250 g Linsen für 2 Portionen → 500 g für 4; „n. B. Salz“ bleibt ohne Menge
    assert [line.quantity for line in recipe.ingredients] == [500, 2, 1, 800, None, 400]
    assert recipe.ingredients[0].raw_text == "250 g Linsen, rote"
    assert (
        recipe.note == "Gesamtzeit 1 h 15 min · Bei Chefkoch für 2 Portionen, auf 4 hochgerechnet"
    )
    assert result.created[0].scaled_from == 2


def test_scaling_keeps_nutrients_per_serving(session: Session) -> None:
    lentils = make_food(session, "Rote Linsen", kcal=340, protein_g=24, fat_g=1.5, carbs_g=50)
    base = create_base(session, "Linsen")
    base.default_food = lentils
    link_name(session, "Linsen", base)
    groups = [{"ingredients": [{"amount": 250.0, "unit": "g", "name": "Linsen"}]}]
    client = FakeChefkoch(
        **{
            f"r{ID_A}": _api(ID_A, "Dal 2", servings=2, ingredientGroups=groups),
            f"r{ID_B}": _api(ID_B, "Dal 4", servings=4, ingredientGroups=groups),
        }
    )

    _run(session, client, f"{ID_A}\n{ID_B}")

    scaled = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    unscaled = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_B)
    assert scaled is not None and unscaled is not None
    # 250 g für 2 Portionen = 125 g je Portion, hochgerechnet unverändert
    assert summarize(scaled).per_serving.kcal == pytest.approx(340 * 1.25)
    assert summarize(unscaled).per_serving.kcal == pytest.approx(340 * 0.625)


@pytest.mark.parametrize("servings", [4, 6])
def test_recipe_with_enough_servings_stays(session: Session, servings: int) -> None:
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Dal", servings=servings)})

    result = _run(session, client, ID_A)

    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    assert recipe.servings == servings
    assert recipe.ingredients[0].quantity == 250
    assert "hochgerechnet" not in (recipe.note or "")
    assert result.created[0].scaled_from is None


def test_fractional_servings_below_minimum_are_scaled(session: Session) -> None:
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Dal", servings=3.5)})

    _run(session, client, ID_A)

    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    assert recipe.servings == 4
    assert recipe.ingredients[0].quantity == pytest.approx(250 * 4 / 3.5)


def test_cake_with_springform_is_not_scaled(session: Session) -> None:
    sizes = [{"id": "springform", "size": "SF-26"}]
    client = FakeChefkoch(
        **{f"r{ID_A}": _api(ID_A, "Käsekuchen", servings=1, applianceSizes=sizes)}
    )

    _run(session, client, ID_A)

    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    assert recipe.servings == 1
    assert recipe.ingredients[0].quantity == 250


def test_known_recipe_is_never_scaled(session: Session) -> None:
    draft = {"source_id": ID_A, "title": "Dal", "servings": 2, "ingredients": ["250 g Linsen"]}
    import_drafts(session, CHEFKOCH_SOURCE, [draft])
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Dal", servings=2)})

    _run(session, client, ID_A)

    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    assert recipe.servings == 2


def test_import_page_shows_scaling(
    ingress_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Dal", servings=2)})
    monkeypatch.setattr(imports_page, "chefkoch_client", lambda: client)

    page = ingress_client.post("/settings/import/chefkoch", data={"links": ID_A}).text

    assert "neu, von 2 auf 4 Portionen hochgerechnet" in page


# Seite


@pytest.fixture
def fake_chefkoch(monkeypatch: pytest.MonkeyPatch) -> FakeChefkoch:
    client = FakeChefkoch(**{f"r{ID_A}": _api(ID_A, "Linsen-Dal")})
    monkeypatch.setattr(imports_page, "chefkoch_client", lambda: client)
    monkeypatch.setattr("web.recipe_import.REQUEST_DELAY_SECONDS", 0)
    return client


def test_import_page_has_chefkoch_form(ingress_client: TestClient) -> None:
    page = ingress_client.get("/settings/import").text

    assert "Rezepte von Chefkoch" in page
    assert 'name="links"' in page


def test_import_page_imports_and_links_the_recipe(
    ingress_client: TestClient, session: Session, fake_chefkoch: FakeChefkoch
) -> None:
    page = ingress_client.post(
        "/settings/import/chefkoch", data={"links": f"{ID_A}\n{ID_B}\nunsinn"}
    ).text

    recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, ID_A)
    assert recipe is not None
    assert f'href="/recipes/{recipe.id}"' in page or f"/recipes/{recipe.id}" in page
    assert "1 neu, 0 schon vorhanden, 1 übersprungen" in page
    assert "Rezept bei Chefkoch nicht gefunden (404)." in page
    assert "unsinn" in page


def test_import_page_puts_open_ids_back_into_the_field(
    ingress_client: TestClient, fake_chefkoch: FakeChefkoch
) -> None:
    fake_chefkoch.unreachable_at = ID_A

    page = ingress_client.post("/settings/import/chefkoch", data={"links": f"{ID_A}\n{ID_B}"}).text

    assert "Chefkoch ist gerade nicht erreichbar." in page
    assert f"{ID_A}\n{ID_B}</textarea>" in page


def test_import_page_needs_input(ingress_client: TestClient, migrated: Settings) -> None:
    page = ingress_client.post("/settings/import/chefkoch", data={"links": "  \n# nur Notiz"}).text

    assert "Bitte mindestens einen Link oder eine ID eingeben." in page
