"""Chefkoch-API → Rezeptentwurf (0.8.0 Schritt C1).

Die Testdaten sind eigene, kurze Beispiele im Aufbau der API, keine Texte von Chefkoch.
"""

from typing import Any

import pytest

from modules.importers.chefkoch_recipe import (
    ChefkochPlusError,
    ChefkochRecipeError,
    category_from_tags,
    draft_from_api,
    parse_list,
    recipe_id_from,
)

ID = "1234567890123456"
CATEGORIES = ["Frühstück", "Hauptgericht", "Beilage", "Snack", "Salat", "Dessert", "Getränk"]


def _ingredient(amount: float, unit: str, name: str, usage: str = "") -> dict[str, Any]:
    return {"amount": amount, "unit": unit, "name": name, "usageInfo": usage}


def api_recipe(**changes: Any) -> dict[str, Any]:
    """Antwort im Aufbau von api.chefkoch.de/v2/recipes/<ID>, gekürzt."""
    data: dict[str, Any] = {
        "id": ID,
        "title": "  Linsen-Dal  mit Reis ",
        "servings": 4,
        "isPlus": False,
        "totalTime": 75,
        "siteUrl": f"https://www.chefkoch.de/rezepte/{ID}/Linsen-Dal-mit-Reis.html",
        "instructions": "1. Zwiebel würfeln.\r\n\r\n2. Linsen  kochen. \n\nMit Reis servieren.",
        "fullTags": [{"id": 21, "name": "Hauptspeise"}, {"id": 5, "name": "Vegetarisch"}],
        "ingredientGroups": [
            {
                "header": " ",
                "ingredients": [
                    _ingredient(250.0, "g", "Linsen, rote"),
                    _ingredient(1.0, "m.-große", "Zwiebel(n)"),
                    _ingredient(0.5, "TL", "Kurkuma", "(gemahlen)"),
                    _ingredient(400.0, "ml", "Kokosmilch", "oder Sahne"),
                    _ingredient(0.0, "n. B.", "Salz"),
                ],
            },
            {"header": "Für den Reis:", "ingredients": [_ingredient(200.0, "g", "Reis")]},
        ],
        "applianceSizes": [{"id": "topf", "size": None}],
        "nutrition": {
            "kCalories": 520,
            "proteinContent": 21.5,
            "fatContent": 18.0,
            "carbohydrateContent": 64.0,
            "servingBasis": "portion",
        },
    }
    data.update(changes)
    return data


# Eingabe: Link oder ID


@pytest.mark.parametrize(
    "text",
    [
        ID,
        f" {ID} ",
        f"https://www.chefkoch.de/rezepte/{ID}/Linsen-Dal.html",
        f"https://www.chefkoch.de/rezepte/{ID}/",
        f"https://www.chefkoch.de/rezepte/{ID}",
        f"https://chefkoch.de/rezepte/{ID}/x.html?utm=1",
        f"http://m.chefkoch.de/rezepte/{ID}/x.html",
    ],
)
def test_recipe_id_from_link_or_id(text: str) -> None:
    assert recipe_id_from(text) == ID


@pytest.mark.parametrize(
    "text",
    [
        "",
        "abc",
        "123",
        f"https://evil.example/rezepte/{ID}/x.html",
        f"https://www.chefkoch.de.evil.example/rezepte/{ID}/x.html",
        f"https://www.chefkoch.de/rs/s0/{ID}/Rezepte.html",
        f"ftp://www.chefkoch.de/rezepte/{ID}/x.html",
        "https://cookidoo.de/recipes/recipe/de-DE/r821223",
    ],
)
def test_recipe_id_from_rejects_other_text(text: str) -> None:
    assert recipe_id_from(text) is None


def test_parse_list_keeps_order_drops_duplicates_and_comments() -> None:
    text = f"""
    # Kochbuch „Schnell“
    https://www.chefkoch.de/rezepte/{ID}/Linsen-Dal.html
    111122223333
    {ID}
    keine Ahnung
    """

    result = parse_list(text)

    assert result.recipe_ids == [ID, "111122223333"]
    assert result.invalid == ["keine Ahnung"]


# Entwurf


def test_draft_from_api() -> None:
    draft = draft_from_api(ID, api_recipe(), CATEGORIES)

    assert draft["source_id"] == ID
    assert draft["title"] == "Linsen-Dal mit Reis"
    assert draft["servings"] == 4
    assert draft["source_url"] == f"https://www.chefkoch.de/rezepte/{ID}/Linsen-Dal-mit-Reis.html"
    assert draft["category"] == "Hauptgericht"
    assert draft["total_time"] == "1 h 15 min"
    assert draft["ingredients"] == [
        "250 g Linsen, rote",
        "1 m.-große Zwiebel(n)",
        "0,5 TL Kurkuma (gemahlen)",
        "400 ml Kokosmilch, oder Sahne",
        "n. B. Salz",
        "200 g Reis",
    ]
    assert draft["instructions"] == ["Zwiebel würfeln.", "Linsen kochen.", "Mit Reis servieren."]
    assert draft["springform_cm"] is None


def test_nutrients_only_as_reference_per_portion() -> None:
    draft = draft_from_api(ID, api_recipe(), CATEGORIES)

    assert draft["reference"] == {
        "kcal_per_serving": 520.0,
        "protein_g_per_serving": 21.5,
        "fat_g_per_serving": 18.0,
        "carbs_g_per_serving": 64.0,
    }
    # Regel 2: sonst nirgends Nährwerte im Entwurf
    assert set(draft) - {"reference"} == {
        "source_id",
        "title",
        "servings",
        "source_url",
        "category",
        "total_time",
        "ingredients",
        "instructions",
        "springform_cm",
    }


def test_nutrients_per_piece_are_not_a_reference() -> None:
    nutrition = {"kCalories": 300, "proteinContent": 5, "servingBasis": "piece"}

    draft = draft_from_api(ID, api_recipe(nutrition=nutrition), CATEGORIES)

    assert set(draft["reference"].values()) == {None}


def test_plus_recipe_is_rejected() -> None:
    with pytest.raises(ChefkochPlusError, match="Chefkoch-Plus-Rezepte werden nicht importiert"):
        draft_from_api(ID, api_recipe(isPlus=True), CATEGORIES)


@pytest.mark.parametrize("data", [api_recipe(id="999999999"), [], "x", None])
def test_other_answer_is_rejected(data: object) -> None:
    with pytest.raises(ChefkochRecipeError, match="kein passendes Rezept"):
        draft_from_api(ID, data, CATEGORIES)


def test_missing_title_is_rejected() -> None:
    with pytest.raises(ChefkochRecipeError, match="keinen Titel"):
        draft_from_api(ID, api_recipe(title="  "), CATEGORIES)


@pytest.mark.parametrize(
    "site_url",
    [
        "https://www.chefkoch.de/rezepte/999999999/Anderes.html",
        "https://evil.example/rezepte/1234567890123456/x.html",
        "javascript:alert(1)",
        None,
    ],
)
def test_foreign_link_is_replaced_by_built_link(site_url: object) -> None:
    draft = draft_from_api(ID, api_recipe(siteUrl=site_url), CATEGORIES)

    assert draft["source_url"] == f"https://www.chefkoch.de/rezepte/{ID}"


def test_missing_servings_stay_empty() -> None:
    assert draft_from_api(ID, api_recipe(servings=0), CATEGORIES)["servings"] is None


def test_lines_and_steps_are_limited() -> None:
    many = [_ingredient(1.0, "g", f"Zutat {n}") for n in range(150)]
    data = api_recipe(
        ingredientGroups=[{"header": "", "ingredients": many}],
        instructions="\n".join(f"Schritt {n}" for n in range(150)),
    )

    draft = draft_from_api(ID, data, CATEGORIES)

    assert len(draft["ingredients"]) == 100
    assert len(draft["instructions"]) == 100


def test_broken_ingredients_are_skipped() -> None:
    groups = [{"ingredients": [None, {"amount": 1}, _ingredient(True, "g", "Mehl")]}, "x"]

    draft = draft_from_api(ID, api_recipe(ingredientGroups=groups), CATEGORIES)

    assert draft["ingredients"] == ["g Mehl"]


# Springform


@pytest.mark.parametrize(
    ("sizes", "expected"),
    [
        ([{"id": "springform", "size": "SF-26"}], 26),
        ([{"id": "herd", "size": None}, {"id": "springform", "size": "SF-28"}], 28),
        ([{"id": "springform", "size": "SF-26"}, {"id": "springform", "size": "SF-20"}], None),
        ([{"id": "springform", "size": "SF-26"}, {"id": "springform", "size": "SF-26"}], 26),
        ([{"id": "springform", "size": None}], None),
        ([{"id": "springform", "size": "SF-99"}], None),
        ([{"id": "kastenform", "size": "KF-30"}], None),
        ("x", None),
    ],
)
def test_springform_from_appliance_sizes(sizes: object, expected: int | None) -> None:
    draft = draft_from_api(ID, api_recipe(applianceSizes=sizes), CATEGORIES)

    assert draft["springform_cm"] == expected


# Kategorie (Entscheidung 9)


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        (["Getränk", "Frucht"], "Getränk"),
        (["Shake", "Frühstück"], "Getränk"),
        (["Salat", "Hauptspeise", "Beilage", "Snack"], "Salat"),
        (["Beilage", "Gemüse"], "Beilage"),
        (["Backen", "Kuchen"], "Dessert"),
        (["Torte", "Frühstück"], "Dessert"),
        (["Hauptspeise", "Nudeln"], "Hauptgericht"),
        (["Snack", "Hauptspeise"], "Snack"),
        (["Frühstück"], "Frühstück"),
        (["Dessert", "Creme"], "Dessert"),
        (["Salat"], "Salat"),
        (["Salat", "Hauptspeise"], "Salat"),
        (["Vegetarisch", "Schnell"], None),
        ([], None),
    ],
)
def test_category_rules(tags: list[str], expected: str | None) -> None:
    assert category_from_tags(tags, CATEGORIES) == expected


def test_category_not_in_options_stays_empty() -> None:
    # „Vorspeise“ fehlt in den Optionen dieses Tests
    assert category_from_tags(["Vorspeise"], CATEGORIES) is None
    assert category_from_tags(["Vorspeise"], [*CATEGORIES, "Vorspeise"]) == "Vorspeise"


def test_category_falls_back_to_plain_tags() -> None:
    data = api_recipe(fullTags=None, tags=["Getränk"])

    assert draft_from_api(ID, data, CATEGORIES)["category"] == "Getränk"
