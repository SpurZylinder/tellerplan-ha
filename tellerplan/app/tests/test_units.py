"""Einheiten: Schreibweisen vereinheitlichen und umrechnen (Befund K10)."""

import pytest
from sqlalchemy.orm import Session

from factories import make_food, make_recipe
from modules.foods.models import FoodUnit
from modules.foods.service import set_unit
from modules.foods.units import canonical_unit, to_base_unit, to_display_unit
from modules.nutrition.service import to_grams
from modules.recipes.service import IngredientInput, add_ingredient, ingredient_label, update_line


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("EL", "EL"),
        ("el", "EL"),
        (" El ", "EL"),
        ("Stk.", "Stück"),
        ("stück", "Stück"),
        ("gr", "g"),
        ("dose", "Dose"),
        ("Dosen", "Dose"),
        ("Zehe", "Zehe"),  # unbekannt: bleibt
    ],
)
def test_canonical_unit(text: str, expected: str) -> None:
    assert canonical_unit(text) == expected


def test_kilogram_and_litre_become_base_units() -> None:
    assert to_base_unit(1.5, "kg") == (1500, "g")
    assert to_base_unit(0.5, "L") == (500, "ml")
    assert to_base_unit(2, "el") == (2, "EL")


def test_large_amounts_are_shown_in_the_larger_unit() -> None:
    assert to_display_unit(1500, "g") == (1.5, "kg")
    assert to_display_unit(999, "g") == (999, "g")
    assert to_display_unit(1000, "ml") == (1, "l")
    assert to_display_unit(3, "EL") == (3, "EL")


@pytest.mark.parametrize("typed", ["Dose", "dose", "Dosen", " dosen "])
def test_typed_spellings_of_a_unit_are_the_same(session: Session, typed: str) -> None:
    # B8: von Hand eingetragen wie beim Import
    food = make_food(session, "Kichererbsen", units={"Dose": 240})
    recipe = make_recipe(session, "Curry", ingredients=[])

    line = add_ingredient(
        session, recipe, IngredientInput(food_id=food.id, quantity=2, unit=typed, is_optional=False)
    )

    assert (line.unit, line.grams) == ("Dose", 480)
    assert ingredient_label(line) == "2 Dosen Kichererbsen"

    update_line(session, line, "Kichererbsen", 1, typed, False)

    assert (line.unit, line.grams) == ("Dose", 240)
    assert ingredient_label(line) == "1 Dose Kichererbsen"


def test_unit_of_a_food_is_not_added_twice(session: Session) -> None:
    food = make_food(session, "Kichererbsen")

    set_unit(session, food, "Dosen", 400)
    set_unit(session, food, "dose", 240)

    assert [(unit.name, unit.grams) for unit in food.units] == [("Dose", 240)]


def test_unit_stored_in_the_old_spelling_still_counts(session: Session) -> None:
    food = make_food(session, "Kichererbsen")
    food.units.append(FoodUnit(name="Dosen", grams=240))

    assert to_grams(food, 1, "Dose") == 240

    # beide Schreibweisen gepflegt: „Dose“ gilt, unabhängig von der Reihenfolge
    food.units.insert(0, FoodUnit(name="Dose", grams=250))

    assert to_grams(food, 1, "Dosen") == 250
