"""Springform umrechnen (0.8.0 Schritt S1): Mengen und Portionen wachsen mit der Fläche."""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from conftest import MEMBER_ID
from factories import make_food, make_recipe
from main import create_app
from modules.diary.service import log_recipe
from modules.importers.service import import_drafts
from modules.planner.service import add_entry
from modules.recipes.models import Recipe
from modules.recipes.service import (
    RecipeInput,
    find_recipe_by_source,
    get_recipe,
    is_rescaled,
    rescale_springform,
    springform_rescale,
    summarize,
    update_recipe,
    valid_springform,
)
from security import INGRESS_PROXY_IP
from settings import Settings
from supervisor import TOKEN_ENV_VAR

DAY = date(2026, 12, 22)
FACTOR_26_TO_28 = (28 / 26) ** 2


def _cake(session: Session, springform_cm: int | None = 26) -> Recipe:
    """Kuchen für 12 Stück: 300 g Mehl, 3 Eier, Salz ohne Menge."""
    flour = make_food(session, "Mehl", kcal=350, protein_g=10, fat_g=1, carbs_g=72)
    egg = make_food(session, "Ei", kcal=140, protein_g=12, fat_g=10, carbs_g=1, units={"Stück": 60})
    salt = make_food(session, "Salz", kcal=0, protein_g=0, fat_g=0, carbs_g=0)
    recipe = make_recipe(
        session,
        title="Rührkuchen",
        servings=12,
        ingredients=[(flour, 300, "g"), (egg, 3, "Stück"), (salt, None, None)],
    )
    recipe.springform_cm = springform_cm
    session.flush()
    return recipe


def _quantities(recipe: Recipe) -> list[float | None]:
    return [ingredient.quantity for ingredient in recipe.ingredients]


def test_rescale_26_to_28_scales_quantities_and_servings(session: Session) -> None:
    recipe = _cake(session)

    change = rescale_springform(session, recipe, 28)

    assert change is not None
    assert change.factor == pytest.approx(FACTOR_26_TO_28)
    assert change.factor == pytest.approx(1.16, abs=0.01)
    assert _quantities(recipe) == [
        pytest.approx(300 * FACTOR_26_TO_28),
        pytest.approx(3 * FACTOR_26_TO_28),
        None,
    ]
    assert recipe.ingredients[0].grams == pytest.approx(300 * FACTOR_26_TO_28)
    assert recipe.servings == pytest.approx(12 * FACTOR_26_TO_28)
    assert recipe.springform_cm == 28
    assert recipe.springform_source_cm == 26
    assert is_rescaled(recipe)


def test_rescale_keeps_nutrients_per_serving(session: Session) -> None:
    recipe = _cake(session)
    before = summarize(recipe).per_serving

    rescale_springform(session, recipe, 28)
    after = summarize(recipe).per_serving

    assert after.kcal == pytest.approx(before.kcal)
    assert after.protein_g == pytest.approx(before.protein_g)


def test_rescale_keeps_raw_text(session: Session) -> None:
    recipe = _cake(session)
    raw = [ingredient.raw_text for ingredient in recipe.ingredients]

    rescale_springform(session, recipe, 28)

    assert [ingredient.raw_text for ingredient in recipe.ingredients] == raw


def test_rescale_to_same_size_changes_nothing(session: Session) -> None:
    recipe = _cake(session)
    rescale_springform(session, recipe, 28)
    quantities, servings = _quantities(recipe), recipe.servings

    assert rescale_springform(session, recipe, 28) is None
    assert _quantities(recipe) == quantities
    assert recipe.servings == servings


def test_rescale_twice_keeps_source_of_first(session: Session) -> None:
    recipe = _cake(session)
    rescale_springform(session, recipe, 28)

    rescale_springform(session, recipe, 30)

    assert recipe.springform_source_cm == 26
    assert recipe.servings == pytest.approx(12 * (30 / 26) ** 2)


def test_rescale_back_to_source_is_no_longer_rescaled(session: Session) -> None:
    recipe = _cake(session)
    rescale_springform(session, recipe, 28)

    rescale_springform(session, recipe, 26)

    assert recipe.servings == pytest.approx(12)
    assert not is_rescaled(recipe)


def test_without_springform_no_rescale(session: Session) -> None:
    recipe = _cake(session, springform_cm=None)

    assert springform_rescale(recipe, 28) is None
    assert rescale_springform(session, recipe, 28) is None
    assert recipe.servings == 12


@pytest.mark.parametrize("target", [0, 9, 41, 100])
def test_rescale_rejects_implausible_target(session: Session, target: int) -> None:
    recipe = _cake(session)

    assert rescale_springform(session, recipe, target) is None
    assert recipe.springform_cm == 26


def test_rescale_leaves_plan_and_diary(session: Session) -> None:
    recipe = _cake(session)
    plan_entry = add_entry(session, DAY, recipe)
    diary_entry = log_recipe(session, "u1", DAY, "Snacks", recipe, servings=1)
    kcal = diary_entry.kcal

    rescale_springform(session, recipe, 28)

    assert plan_entry.servings == 12
    assert diary_entry.kcal == kcal
    assert diary_entry.servings == 1


@pytest.mark.parametrize(
    ("value", "expected"),
    [(26, 26), (26.0, 26), (10, 10), (40, 40), (26.5, None), (9, None), (41, None)],
)
def test_valid_springform(value: object, expected: int | None) -> None:
    assert valid_springform(value) == expected


@pytest.mark.parametrize("value", ["26", None, True, [26]])
def test_valid_springform_rejects_other_types(value: object) -> None:
    assert valid_springform(value) is None


def test_manual_springform_change_drops_rescale_note(session: Session) -> None:
    recipe = _cake(session)
    rescale_springform(session, recipe, 28)

    data = RecipeInput(title=recipe.title, servings=recipe.servings, springform_cm=24)
    update_recipe(session, recipe, data)

    assert recipe.springform_cm == 24
    assert recipe.springform_source_cm is None
    assert not is_rescaled(recipe)


def test_edit_without_springform_change_keeps_rescale_note(session: Session) -> None:
    recipe = _cake(session)
    rescale_springform(session, recipe, 28)

    data = RecipeInput(title="Neuer Titel", servings=recipe.servings, springform_cm=28)
    update_recipe(session, recipe, data)

    assert recipe.springform_source_cm == 26


# Import im Format „tellerplan-recipes“


def _draft(springform: object = 26, **extra: object) -> dict[str, object]:
    return {
        "source_id": "k1",
        "title": "Käsekuchen",
        "servings": 12,
        "ingredients": ["500 g Quark"],
        "springform_cm": springform,
        **extra,
    }


def test_import_sets_springform_for_new_recipe(session: Session) -> None:
    import_drafts(session, "chefkoch", [_draft()])

    recipe = find_recipe_by_source(session, "chefkoch", "k1")
    assert recipe is not None
    assert recipe.springform_cm == 26
    assert recipe.springform_source_cm is None
    # Regel 2: Mengen so, wie die Quelle sie angibt
    assert recipe.ingredients[0].quantity == 500


def test_import_ignores_implausible_springform(session: Session) -> None:
    import_drafts(session, "chefkoch", [_draft(springform="SF-26")])

    recipe = find_recipe_by_source(session, "chefkoch", "k1")
    assert recipe is not None
    assert recipe.springform_cm is None


def test_reimport_keeps_rescaled_springform(session: Session) -> None:
    import_drafts(session, "chefkoch", [_draft()])
    recipe = find_recipe_by_source(session, "chefkoch", "k1")
    assert recipe is not None
    rescale_springform(session, recipe, 28)

    import_drafts(session, "chefkoch", [_draft()])

    assert recipe.springform_cm == 28
    assert recipe.springform_source_cm == 26


def test_reimport_sets_springform_if_missing(session: Session) -> None:
    import_drafts(session, "chefkoch", [_draft(springform=None)])

    import_drafts(session, "chefkoch", [_draft()])

    recipe = find_recipe_by_source(session, "chefkoch", "k1")
    assert recipe is not None
    assert recipe.springform_cm == 26


# Seiten


def test_detail_shows_springform_and_rescale_form(
    ingress_client: TestClient, session: Session
) -> None:
    recipe = _cake(session)
    session.commit()

    page = ingress_client.get(f"/recipes/{recipe.id}").text

    assert "Springform 26 cm" in page
    assert 'name="target" value="28"' in page
    assert "Umrechnen" in page


def test_detail_without_springform_has_no_button(
    ingress_client: TestClient, session: Session
) -> None:
    recipe = _cake(session, springform_cm=None)
    session.commit()

    page = ingress_client.get(f"/recipes/{recipe.id}").text

    assert "Springform" not in page
    assert "Umrechnen" not in page


def test_preview_shows_factor_and_servings_without_changing(
    ingress_client: TestClient, session: Session
) -> None:
    recipe = _cake(session)
    session.commit()

    page = ingress_client.get(f"/recipes/{recipe.id}/springform?target=28").text

    assert "26 cm → 28 cm" in page
    assert "Faktor 1,16" in page
    assert "Portionen 12 → 13,92" in page
    session.expire_all()
    assert get_recipe(session, recipe.id).servings == 12  # type: ignore[union-attr]


def test_preview_rejects_implausible_target(ingress_client: TestClient, session: Session) -> None:
    recipe = _cake(session)
    session.commit()

    page = ingress_client.get(f"/recipes/{recipe.id}/springform?target=abc").text

    assert "Zielgröße" in page
    assert "Faktor" not in page


def test_preview_without_springform_is_404(ingress_client: TestClient, session: Session) -> None:
    recipe = _cake(session, springform_cm=None)
    session.commit()

    assert ingress_client.get(f"/recipes/{recipe.id}/springform").status_code == 404


def test_apply_rescales_and_cook_page_shows_note(
    ingress_client: TestClient, session: Session
) -> None:
    recipe = _cake(session)
    session.commit()

    response = ingress_client.post(f"/recipes/{recipe.id}/springform", data={"target": "28"})

    assert response.status_code == 200
    session.expire_all()
    rescaled = get_recipe(session, recipe.id)
    assert rescaled is not None
    assert rescaled.servings == pytest.approx(12 * FACTOR_26_TO_28)
    cook = ingress_client.get(f"/recipes/{recipe.id}/cook").text
    assert "Umgerechnet auf 28 cm (Quelle: 26 cm), Backzeit prüfen." in cook


def test_cook_page_without_rescale_has_no_note(
    ingress_client: TestClient, session: Session
) -> None:
    recipe = _cake(session)
    session.commit()

    cook = ingress_client.get(f"/recipes/{recipe.id}/cook").text

    assert "Springform 26 cm" in cook
    assert "Umgerechnet" not in cook


def test_form_saves_springform(ingress_client: TestClient, session: Session) -> None:
    recipe = _cake(session, springform_cm=None)
    session.commit()

    ingress_client.post(
        f"/recipes/{recipe.id}/edit",
        data={"title": recipe.title, "servings": "12", "springform": "24"},
    )

    session.expire_all()
    assert get_recipe(session, recipe.id).springform_cm == 24  # type: ignore[union-attr]


def test_form_rejects_implausible_springform(ingress_client: TestClient, session: Session) -> None:
    recipe = _cake(session)
    session.commit()

    page = ingress_client.post(
        f"/recipes/{recipe.id}/edit",
        data={"title": recipe.title, "servings": "12", "springform": "5"},
    ).text

    assert "Springform bitte als ganze Zahl von 10 bis 40 cm." in page
    session.expire_all()
    assert get_recipe(session, recipe.id).springform_cm == 26  # type: ignore[union-attr]


def test_member_may_rescale(
    migrated: Settings, options_file: Path, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Umrechnen ist Bearbeiten, und Rezepte bearbeiten darf jeder freigegebene Benutzer."""
    monkeypatch.setenv(TOKEN_ENV_VAR, "supervisor-token")
    recipe = _cake(session)
    session.commit()
    client = TestClient(
        create_app(migrated, options_file),
        base_url=f"http://testserver:{migrated.ingress_port}",
        client=(INGRESS_PROXY_IP, 50000),
        headers={"x-remote-user-id": MEMBER_ID, "x-remote-user-name": "x"},
        follow_redirects=False,
    )
    with client:
        response = client.post(f"/recipes/{recipe.id}/springform", data={"target": "28"})

    assert response.status_code == 303
    session.expire_all()
    assert get_recipe(session, recipe.id).springform_cm == 28  # type: ignore[union-attr]
