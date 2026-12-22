"""Rezept aus der Chefkoch-API → Rezeptentwurf im Format „tellerplan-recipes“.

Reine Logik ohne Netzwerk: Den Abruf übernimmt `chefkoch.ChefkochClient.recipe`. Die
(inoffizielle) API `api.chefkoch.de/v2/recipes/<ID>` liefert ein Rezept als JSON, ohne
Anmeldung und nur mit der ID. Eingabe ist darum ein Link oder nur die ID.

Regel 2: Der Entwurf liefert Titel, Portionen, Link, Quell-ID, rohe Zutatenzeilen und
Kochschritte. Die Nährwerte der API kommen nur als Vergleich (`reference`) mit, und nur,
wenn sie für eine Portion gelten (bei Kuchen gelten sie oft für ein Stück).

Die Zutatenzeilen werden aus den Feldern der API so gebaut, wie Chefkoch sie zeigt
(„1 m.-große Zwiebel(n)“, „n. B. Salz und Pfeffer“). Die Zeilen versteht der Zeilenparser,
der Importer deutet sie nicht.

Chefkoch-Plus-Rezepte werden nicht importiert (Entscheidung 11 in Version-0.8.0).

Die Antwort gilt als nicht vertrauenswürdig: Die ID muss zur Anfrage passen, Texte
werden gekürzt, Zeilen und Schritte begrenzt, der Link nur übernommen, wenn er auf die
Rezeptseite dieser ID zeigt.
"""

import html
import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from modules.importers.cookidoo_page import MAX_INGREDIENT_LINES, clean_text
from modules.recipes.service import valid_springform

# Chefkoch-IDs sind lange Zahlen, z. B. „1082671214034473“
RECIPE_ID_PATTERN = re.compile(r"\d{4,20}")
RECIPE_HOSTS = ("www.chefkoch.de", "chefkoch.de", "m.chefkoch.de")
RECIPE_PATH = re.compile(r"^/rezepte/(\d{4,20})(?:/|$)")
RECIPE_URL = "https://www.chefkoch.de/rezepte/{recipe_id}"
# Wie `recipe.source_url`
MAX_URL_LENGTH = 500
# Weit über jedem echten Rezept; schützt vor ausufernden Antworten
MAX_STEPS = 100
MAX_STEP_LENGTH = 2000
# Nummern am Anfang eines Absatzes („1. Zwiebeln würfeln“); die Kochen-Seite zählt selbst
STEP_NUMBER = re.compile(r"^\d{1,3}[.)]\s+")
MINUTES_PER_HOUR = 60
# Nährwerte der API pro Portion → Felder von `reference`
REFERENCE_KEYS = {
    "kcal_per_serving": "kCalories",
    "protein_g_per_serving": "proteinContent",
    "fat_g_per_serving": "fatContent",
    "carbs_g_per_serving": "carbohydrateContent",
}
PORTION_BASIS = "portion"
SPRINGFORM_ID = "springform"
SPRINGFORM_SIZE = re.compile(r"(\d{1,2})")

# Kategorie aus den Tags (Entscheidung 9); die erste passende Regel gilt
DRINK_TAGS = frozenset({"Getränk", "Getränke", "Shake"})
SALAD_TAG = "Salat"
CAKE_TAGS = frozenset({"Kuchen", "Torte"})
DRINK_CATEGORY = "Getränk"
CAKE_CATEGORY = "Dessert"
# Mahlzeit bei Chefkoch → Kategorie in Tellerplan
MEAL_CATEGORIES = {
    "Hauptspeise": "Hauptgericht",
    "Vorspeise": "Vorspeise",
    "Beilage": "Beilage",
    "Dessert": "Dessert",
    "Snack": "Snack",
    "Frühstück": "Frühstück",
}


class ChefkochRecipeError(ValueError):
    """Die Antwort enthält kein passendes Rezept."""


class ChefkochPlusError(ChefkochRecipeError):
    """Chefkoch-Plus-Rezept; wird nicht importiert."""


@dataclass(frozen=True)
class RecipeList:
    """Eingegebene Liste: erkannte IDs (ohne Doppelte, in Reihenfolge) und unklare Zeilen."""

    recipe_ids: list[str] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)


def recipe_id_from(text: str) -> str | None:
    """ID aus einem Chefkoch-Link oder einer nackten ID; sonst None.

    Der Titel im Link spielt keine Rolle, Chefkoch leitet jede Schreibweise weiter.
    """
    text = text.strip()
    if RECIPE_ID_PATTERN.fullmatch(text):
        return text
    parts = urlsplit(text)
    if parts.scheme not in ("https", "http") or parts.hostname not in RECIPE_HOSTS:
        return None
    match = RECIPE_PATH.match(parts.path)
    return match.group(1) if match else None


def parse_list(text: str) -> RecipeList:
    """Je Zeile ein Link oder eine ID; leere Zeilen und Zeilen mit „#“ davor zählen nicht."""
    result = RecipeList()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        recipe_id = recipe_id_from(line)
        if recipe_id is None:
            result.invalid.append(line[:200])
        elif recipe_id not in result.recipe_ids:
            result.recipe_ids.append(recipe_id)
    return result


def recipe_url(recipe_id: str) -> str:
    return RECIPE_URL.format(recipe_id=recipe_id)


def _site_url(recipe_id: str, value: object) -> str:
    """Link aus der Antwort, wenn er auf die Rezeptseite dieser ID zeigt, sonst gebaut."""
    if (
        isinstance(value, str)
        and value.startswith("https://www.chefkoch.de/")
        and len(value) <= MAX_URL_LENGTH
        and recipe_id_from(value) == recipe_id
    ):
        return value
    return recipe_url(recipe_id)


def _amount(value: object) -> str:
    """0,5 statt 0.5; 0 oder keine Zahl → keine Menge („n. B. Salz“)."""
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        return ""
    return f"{round(value, 3):g}".replace(".", ",")


def _ingredient_line(ingredient: object) -> str:
    """„500 g Spätzle, frische (Kühlregal)“ aus Menge, Einheit, Name und Zusatz."""
    if not isinstance(ingredient, dict):
        return ""
    name = clean_text(ingredient.get("name"))
    if not name:
        return ""
    head = " ".join(
        part
        for part in (_amount(ingredient.get("amount")), clean_text(ingredient.get("unit")), name)
        if part
    )
    usage = clean_text(ingredient.get("usageInfo"))
    if usage and not usage.startswith((",", "(")):
        usage = f", {usage}"
    elif usage.startswith("("):
        usage = f" {usage}"
    return clean_text(head + usage)


def _ingredients(groups: object) -> list[str]:
    """Zeilen aller Zutatengruppen in Reihenfolge; Gruppenüberschriften fallen weg."""
    lines: list[str] = []
    for group in groups if isinstance(groups, list) else []:
        items = group.get("ingredients") if isinstance(group, dict) else None
        for ingredient in items if isinstance(items, list) else []:
            line = _ingredient_line(ingredient)
            if line:
                lines.append(line)
    return lines[:MAX_INGREDIENT_LINES]


def _steps(text: object) -> list[str]:
    """Ein Schritt je Absatz bzw. Zeile; Nummern vorne fallen weg, Leerraum vereinheitlicht."""
    if not isinstance(text, str):
        return []
    steps = []
    for raw in text.splitlines():
        step = " ".join(html.unescape(raw).split())
        step = STEP_NUMBER.sub("", step)
        if step:
            steps.append(step[:MAX_STEP_LENGTH])
    return steps[:MAX_STEPS]


def _tags(data: dict[str, Any]) -> list[str]:
    """Tag-Namen aus `fullTags`, ersatzweise aus `tags`."""
    full = data.get("fullTags")
    if isinstance(full, list):
        names = [item.get("name") for item in full if isinstance(item, dict)]
    else:
        names = data.get("tags") if isinstance(data.get("tags"), list) else []
    return [name.strip() for name in names if isinstance(name, str) and name.strip()]


def category_from_tags(tags: Iterable[str], allowed: Collection[str]) -> str | None:
    """Kategorie nach Entscheidung 9; nur ein Wert aus `allowed` (`recipe_categories`).

    1. Getränk oder Shake → Getränk
    2. Salat → Salat (auch ohne „Beilage“, ergänzt 2026-12-22)
    3. Kuchen oder Torte → Dessert
    4. sonst die erste Mahlzeit, übersetzt mit `MEAL_CATEGORIES`
    """
    ordered = list(tags)
    present = set(ordered)
    if present & DRINK_TAGS:
        category = DRINK_CATEGORY
    elif SALAD_TAG in present:
        category = SALAD_TAG
    elif present & CAKE_TAGS:
        category = CAKE_CATEGORY
    else:
        category = next((MEAL_CATEGORIES[tag] for tag in ordered if tag in MEAL_CATEGORIES), None)
    return category if category in allowed else None


def _springform(sizes: object) -> int | None:
    """„SF-26“ → 26; mehrere verschiedene Springformen → None.

    Ein Rezept mit zwei Formen lässt sich nicht mit einem Faktor umrechnen.
    """
    found = set()
    for item in sizes if isinstance(sizes, list) else []:
        if not isinstance(item, dict) or item.get("id") != SPRINGFORM_ID:
            continue
        match = SPRINGFORM_SIZE.search(str(item.get("size") or ""))
        size = valid_springform(int(match.group(1))) if match else None
        if size is not None:
            found.add(size)
    return found.pop() if len(found) == 1 else None


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or value < 0:
        return None
    return float(value)


def _reference(nutrition: object) -> dict[str, float | None]:
    """Nährwerte pro Portion laut Chefkoch, nur zum Vergleich; pro Stück o. Ä. → leer."""
    values = nutrition if isinstance(nutrition, dict) else {}
    per_portion = values.get("servingBasis") == PORTION_BASIS
    return {
        key: _number(values.get(name)) if per_portion else None
        for key, name in REFERENCE_KEYS.items()
    }


def _servings(value: object) -> float | None:
    number = _number(value)
    return number if number else None


def _duration(minutes: object) -> str | None:
    """75 → „1 h 15 min“; 0 oder keine Zahl → None."""
    if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
        return None
    hours, rest = divmod(minutes, MINUTES_PER_HOUR)
    parts = [f"{hours} h"] if hours else []
    if rest:
        parts.append(f"{rest} min")
    return " ".join(parts)


def draft_from_api(recipe_id: str, data: object, categories: Collection[str]) -> dict[str, Any]:
    """Rezeptentwurf aus der API-Antwort; Fehler als `ChefkochRecipeError`."""
    if not isinstance(data, dict) or str(data.get("id")) != recipe_id:
        raise ChefkochRecipeError("Chefkoch liefert kein passendes Rezept.")
    if data.get("isPlus") is True:
        raise ChefkochPlusError("Chefkoch-Plus-Rezepte werden nicht importiert.")
    title = clean_text(data.get("title"))
    if not title:
        raise ChefkochRecipeError("Das Rezept hat keinen Titel.")
    return {
        "source_id": recipe_id,
        "title": title,
        "servings": _servings(data.get("servings")),
        "source_url": _site_url(recipe_id, data.get("siteUrl")),
        "category": category_from_tags(_tags(data), categories),
        "total_time": _duration(data.get("totalTime")),
        "ingredients": _ingredients(data.get("ingredientGroups")),
        "instructions": _steps(data.get("instructions")),
        "springform_cm": _springform(data.get("applianceSizes")),
        "reference": _reference(data.get("nutrition")),
    }
