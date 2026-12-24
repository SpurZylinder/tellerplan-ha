"""Rezeptseite von Einfach Backen → Rezeptentwurf (0.8.0 Schritt C2).

Die Testdaten sind eigene, kurze Beispiele im Aufbau der Seite, keine Texte von dort.
"""

import json
from typing import Any

import pytest

from modules.importers.einfachbacken_page import draft_from_page, parse_list, slug_from
from modules.importers.schema_recipe import RecipePageError, instructions

SLUG = "moehrenkuchen-saftig"
CATEGORIES = ["Hauptgericht", "Dessert"]


def recipe_page(tin: str | None = "26_rund", **changes: Any) -> str:
    """Seite im Aufbau von einfachbacken.de: JSON-LD unter `@graph`, Backform maskiert."""
    recipe: dict[str, Any] = {
        "@type": "Recipe",
        "name": "Möhrenkuchen &ndash; saftig",
        "recipeYield": "12 Stücke",
        "totalTime": "PT1H10M",
        "recipeIngredient": ["3 Ei (Gr. M)", "200 g  Möhren", "Etwas Butter für die Form"],
        "recipeInstructions": [
            {"@type": "HowToStep", "text": "Springform (Ø 26 cm)\xa0fetten."},
            {"@type": "HowToStep", "text": "Teig rühren und backen.\xa0"},
        ],
        "recipeCategory": "Rührkuchen",
        "nutrition": {"calories": "232", "proteinContent": "4.00", "fatContent": "9.00"},
    }
    recipe.update(changes)
    graph = {"@context": "https://schema.org", "@graph": [{"@type": "WebPage"}, recipe]}
    size = f'\\"{tin}\\"' if tin else "null"
    return (
        f'<script id="json-ld" type="application/ld+json">{json.dumps(graph)}</script>'
        f'<script>push("{{\\"backformSize\\":{size},\\"x\\":1}}")</script>'
    )


def test_draft_has_everything_but_nutrients() -> None:
    assert draft_from_page(SLUG, recipe_page(), CATEGORIES) == {
        "source_id": SLUG,
        "title": "Möhrenkuchen – saftig",
        "servings": 12,
        "scale_servings": True,
        "source_url": f"https://www.einfachbacken.de/rezepte/{SLUG}",
        "category": "Dessert",
        "total_time": "1 h 10 min",
        "ingredients": ["3 Ei (Gr. M)", "200 g Möhren", "Etwas Butter für die Form"],
        "instructions": ["Springform (Ø 26 cm) fetten.", "Teig rühren und backen."],
        "springform_cm": 26,
        "reference": {
            "kcal_per_serving": 232,
            "protein_g_per_serving": 4,
            "fat_g_per_serving": 9,
            "carbs_g_per_serving": None,
        },
    }


@pytest.mark.parametrize("recipe_yield", ["1 Brot", "1 Torte", "1 Blech", "2 Brote"])
def test_whole_cake_is_not_scaled_and_has_no_reference(recipe_yield: str) -> None:
    draft = draft_from_page(SLUG, recipe_page(recipeYield=recipe_yield), CATEGORIES)

    assert draft["servings"] == int(recipe_yield[0])
    assert draft["scale_servings"] is False
    assert set(draft["reference"].values()) == {None}


def test_category_only_from_the_options() -> None:
    assert draft_from_page(SLUG, recipe_page(), ["Hauptgericht"])["category"] is None


@pytest.mark.parametrize("tin", [None, "30x40_eckig", "25_kasten", "99_rund"])
def test_other_tins_are_ignored(tin: str | None) -> None:
    assert draft_from_page(SLUG, recipe_page(tin=tin), CATEGORIES)["springform_cm"] is None


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("Eine Springform fetten.", 26),
        ("Eine 26er Springform fetten.", 26),
        ("Kekse (Ø 5 cm) ausstechen.", 26),
        ("Springform (Ø 20 cm) und eine zweite (Ø 26 cm) fetten.", None),
        ("Eine 20er-Springform fetten.", None),
        ("Springform (20 cm) fetten.", None),
    ],
)
def test_several_tin_sizes_leave_the_form_open(step: str, expected: int | None) -> None:
    page = recipe_page(recipeInstructions=[{"@type": "HowToStep", "text": step}])

    assert draft_from_page(SLUG, page, CATEGORIES)["springform_cm"] == expected


@pytest.mark.parametrize("page", ["<html></html>", recipe_page(name=" "), recipe_page(name=None)])
def test_page_without_recipe_or_title_is_rejected(page: str) -> None:
    with pytest.raises(RecipePageError):
        draft_from_page(SLUG, page, CATEGORIES)


@pytest.mark.parametrize(
    "link",
    [
        f"https://www.einfachbacken.de/rezepte/{SLUG}",
        f"http://einfachbacken.de/rezepte/{SLUG}/",
        f" https://www.einfachbacken.de/rezepte/{SLUG}?utm=x#schritt-1 ",
    ],
)
def test_slug_from_link(link: str) -> None:
    assert slug_from(link) == SLUG


@pytest.mark.parametrize(
    "link",
    [
        SLUG,
        "https://www.einfachbacken.de/magazin/kuchen",
        "https://www.einfachbacken.de/rezepte/",
        "https://www.einfachbacken.de/rezepte/a/b",
        "https://www.einfachbacken.de.evil.example/rezepte/kuchen",
        "https://evil.example/https://www.einfachbacken.de/rezepte/kuchen",
        "javascript://www.einfachbacken.de/rezepte/kuchen",
        "https://[kaputt/rezepte/kuchen",
        "https://www.einfachbacken.de/rezepte/" + "a" * 101,
    ],
)
def test_other_links_are_rejected(link: str) -> None:
    assert slug_from(link) is None


def test_list_skips_notes_and_doubles() -> None:
    link = f"https://www.einfachbacken.de/rezepte/{SLUG}"

    result = parse_list(f"# Kuchen\n\n{link}\n{link}/\nunsinn")

    assert result.recipe_ids == [SLUG]
    assert result.invalid == ["unsinn"]


def test_instructions_with_sections_and_plain_text() -> None:
    def section(name: str, *steps: str) -> dict[str, Any]:
        items = [{"@type": "HowToStep", "text": step} for step in steps]
        return {"@type": "HowToSection", "name": name, "itemListElement": items}

    several = [section("Teig", "Rühren.", "Backen."), section("Creme", "Schlagen.")]
    assert instructions(several) == ["## Teig", "Rühren.", "Backen.", "## Creme", "Schlagen."]
    assert instructions([section("Zubereitung", "Rühren.")]) == ["Rühren."]
    assert instructions("Rühren.\n\nBacken.") == ["Rühren.", "Backen."]
    assert instructions(["Rühren.", 5, {"text": None}]) == ["Rühren."]
    assert instructions(None) == []
