"""Ausgewählte Vorratsartikel ab großer Menge auf die Einkaufsliste (Schritt E2)."""

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import clock
from factories import make_food, make_recipe
from modules.foods.models import Food
from modules.planner.models import PlanEntry
from modules.planner.service import add_entry
from modules.recipes.models import RecipeIngredient
from modules.shopping.service import (
    BulkRule,
    ListItem,
    ShoppingList,
    build_shopping_list,
    planned_writes,
    send_shopping_list,
)

MONDAY = date(2026, 10, 19)
PANTRY = ["salz", "mehl", "zucker", "puderzucker", "öl", "wasser"]
RULE = BulkRule(["mehl", "öl"], 500)


@pytest.fixture
def flour(session: Session) -> Food:
    return make_food(session, "Weizenmehl", units={"EL": 10})


def _plan(
    session: Session,
    food: Food,
    quantity: float | None,
    unit: str | None = "g",
    servings: float | None = None,
    title: str = "Brot",
) -> PlanEntry:
    recipe = make_recipe(session, title, servings=2, ingredients=[(food, quantity, unit)])
    return add_entry(session, MONDAY, recipe, servings)


def _build(
    session: Session, rule: BulkRule = RULE, entry_ids: set[int] | None = None
) -> ShoppingList:
    return build_shopping_list(session, MONDAY, MONDAY, PANTRY, entry_ids=entry_ids, bulk_rule=rule)


def _names(shopping: ShoppingList) -> tuple[list[str], list[str]]:
    return [i.name for i in shopping.items], [i.name for i in shopping.pantry]


@pytest.mark.parametrize(
    ("quantity", "unit", "bought"),
    [
        (500, "g", False),  # genau die Grenze bleibt Vorrat
        (501, "g", True),
        (0.5, "kg", False),
        (0.6, "kg", True),
        (50, "EL", False),
        (51, "EL", True),
        (3, "Tasse", False),  # keine Grammzahl bekannt
    ],
)
def test_limit(session: Session, flour: Food, quantity: float, unit: str, bought: bool) -> None:
    _plan(session, flour, quantity, unit)

    items, pantry = _names(_build(session))

    assert (items, pantry) == ((["Weizenmehl"], []) if bought else ([], ["Weizenmehl"]))


def test_millilitres_use_the_unit_of_the_food(session: Session) -> None:
    oil = make_food(session, "Rapsöl", units={"ml": 0.92})
    _plan(session, oil, 0.6, "l")

    (check,) = _build(session).bulk

    assert (check.needed, check.is_bought) == ("552 g", True)


def test_not_chosen_stays_pantry_at_any_amount(session: Session) -> None:
    _plan(session, make_food(session, "Trinkwasser"), 3000)

    shopping = _build(session)

    assert _names(shopping) == ([], ["Trinkwasser"])
    assert shopping.bulk == []


def test_nothing_is_chosen_by_default(session: Session, flour: Food) -> None:
    _plan(session, flour, 900)

    assert _names(build_shopping_list(session, MONDAY, MONDAY, PANTRY)) == ([], ["Weizenmehl"])


def test_keyword_must_be_on_the_pantry_list(session: Session) -> None:
    # Reis ist kein Vorrat und kommt ohnehin auf die Liste; kein Vergleich
    _plan(session, make_food(session, "Reis"), 100)

    shopping = _build(session, BulkRule(["reis"], 500))

    assert _names(shopping) == (["Reis"], [])
    assert shopping.bulk == []


def test_most_specific_keyword_decides(session: Session) -> None:
    _plan(session, make_food(session, "Puderzucker"), 900)

    assert _names(_build(session, BulkRule(["zucker"], 500))) == ([], ["Puderzucker"])
    assert _names(_build(session, BulkRule(["puderzucker"], 500))) == (["Puderzucker"], [])


def test_recipes_and_servings_are_added_up(session: Session, flour: Food) -> None:
    first = _plan(session, flour, 200, servings=3)  # 300 g
    _plan(session, flour, 300, title="Pizza")

    both = _build(session)
    alone = _build(session, entry_ids={first.id})

    assert [(i.name, i.description, i.from_pantry) for i in both.items] == [
        ("Weizenmehl", "600 g", True)
    ]
    assert [(c.needed, c.limit, c.is_bought) for c in both.bulk] == [("600 g", "500 g", True)]
    assert _names(alone) == ([], ["Weizenmehl"])
    assert [(c.needed, c.is_bought) for c in alone.bulk] == [("300 g", False)]


def test_rounding_does_not_exceed_the_limit(session: Session, flour: Food) -> None:
    for title in ("A", "B", "C"):
        _plan(session, flour, 500 / 3 + 0.01, title=title)

    assert _names(_build(session))[0] == []


def test_unknown_amount_is_reported(session: Session, flour: Food) -> None:
    _plan(session, flour, 300)
    _plan(session, flour, None, None, title="Soße")

    (check,) = _build(session).bulk

    assert (check.grams, check.incomplete) == (300, True)


def test_unmatched_line_counts_grams_only(session: Session) -> None:
    recipe = make_recipe(session, "Kuchen")
    for position, (quantity, unit) in enumerate([(0.6, "kg"), (2, "EL")], start=1):
        recipe.ingredients.append(
            RecipeIngredient(
                position=position, raw_text="Mehl", name="Mehl", quantity=quantity, unit=unit
            )
        )
    session.flush()
    add_entry(session, MONDAY, recipe)

    (check,) = _build(session).bulk

    assert (check.grams, check.incomplete, check.is_bought) == (600, True, True)


class FakeList:
    def __init__(self) -> None:
        self.items: dict[str, str] = {}

    def open_items(self) -> list[ListItem]:
        return [ListItem(name, name, text) for name, text in self.items.items()]

    def add(self, name: str, description: str) -> None:
        self.items[name] = description

    def update(self, item: str, description: str) -> None:
        self.items[item] = description


def test_sending_recipe_by_recipe_brings_the_whole_amount(session: Session, flour: Food) -> None:
    # Jedes Rezept allein liegt unter der Grenze
    _plan(session, flour, 300)
    _plan(session, flour, 300, title="Pizza")
    target = FakeList()
    progress: list[int] = []
    shopping = _build(session)

    result = send_shopping_list(session, shopping, target, "todo.x", progress.append)

    assert target.items == {"Weizenmehl": "600 g"}
    assert planned_writes(shopping) == progress[-1] == 2
    assert result.recipes_sent == 2


# --- Seiten ---------------------------------------------------------------


def _options(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_choice_is_opt_in_and_saved(ingress_client: TestClient, options_file: Path) -> None:
    assert 'href="/settings/pantry"' in ingress_client.get("/settings").text
    page = ingress_client.get("/settings/pantry").text
    assert 'value="mehl">' in page
    assert " checked" not in page
    assert 'name="max_grams" value="500"' in page

    saved = ingress_client.post(
        "/settings/pantry", data={"chosen": ["mehl", "unbekannt"], "max_grams": "750 g"}
    ).text

    assert "Gespeichert." in saved
    assert 'value="mehl" checked>' in saved
    assert _options(options_file)["pantry_buy_keywords"] == ["mehl"]
    assert _options(options_file)["pantry_max_grams"] == 750

    ingress_client.post("/settings/pantry", data={"max_grams": "750"})
    assert _options(options_file)["pantry_buy_keywords"] == []


@pytest.mark.parametrize("limit", ["", "0", "viel", "10001", "1,5"])
def test_invalid_limit_saves_nothing(
    ingress_client: TestClient, options_file: Path, limit: str
) -> None:
    text = ingress_client.post(
        "/settings/pantry", data={"chosen": ["mehl"], "max_grams": limit}
    ).text

    assert "Grenze" in text
    assert 'role="alert"' in text
    assert 'value="mehl" checked>' in text  # Auswahl bleibt stehen
    assert "pantry_buy_keywords" not in _options(options_file)


def test_check_page_compares_after_changed_servings(
    ingress_client: TestClient, session: Session, flour: Food
) -> None:
    recipe = make_recipe(session, "Brot", servings=2, ingredients=[(flour, 400, "g")])
    entry = add_entry(session, clock.today(), recipe)
    session.commit()
    ingress_client.post("/settings/pantry", data={"chosen": ["mehl"], "max_grams": "500"})

    before = ingress_client.get("/plan/shopping").text
    after = ingress_client.post(
        "/plan/shopping",
        data={"listed": [entry.id], "servings": ["4"], "chosen": [entry.id]},
    ).text

    assert "400 g gebraucht, Grenze 500 g" in before
    assert "bleibt Vorrat" in before
    assert "800 g gebraucht, Grenze 500 g" in after
    assert "wird gekauft" in after
    assert "Weizenmehl (800 g)" in after
