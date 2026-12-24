"""Rezeptseite von Einfach Backen → Rezeptentwurf im Format „tellerplan-recipes“.

Reine Logik ohne Netzwerk: Den Abruf übernimmt `einfachbacken.EinfachBackenClient`.
Gelesen werden die strukturierten Daten der Seite (`schema_recipe`), dazu die Backform
(`backformSize`) aus den eingebetteten Seitendaten. Quell-ID ist der Slug im Link.

Regel 2: Die Nährwerte der Seite kommen nur als Vergleich (`reference`) mit, und nur,
wenn die Portionen Stücke sind. Bei „1 Torte“ gelten sie für ein Stück, nicht für die Torte.
"""

import re
from collections.abc import Collection
from typing import Any
from urllib.parse import urlsplit

from modules.importers.link_list import RecipeList, parse_lines
from modules.importers.schema_recipe import (
    RecipePageError,
    clean_text,
    duration,
    ingredients,
    instructions,
    recipe_data,
    reference,
    servings,
)
from modules.recipes.service import valid_springform

RECIPE_HOSTS = ("www.einfachbacken.de", "einfachbacken.de")
# Höchstens 100 Zeichen, wie `recipe.source_id`
RECIPE_PATH = re.compile(r"/rezepte/(?=[^/]{1,100}/?$)([a-z0-9]+(?:-+[a-z0-9]+)*)/?")
RECIPE_URL = "https://www.einfachbacken.de/rezepte/{slug}"
# Alles von Einfach Backen (Entscheidung 9 in Version-0.8.0)
CATEGORY = "Dessert"
# Echte Portionen; „1 Brot“ oder „1 Blech“ ist dagegen das ganze Gebäck
PORTION_YIELD = re.compile(r"\b(?:portion(?:en)?|stücke?|person(?:en)?)\b", re.IGNORECASE)
# In den Seitendaten stehen die Anführungszeichen maskiert: \"backformSize\":\"26_rund\"
ROUND_TIN = re.compile(r'\\*"backformSize\\*"\s*:\s*\\*"(\d{1,2})_rund\\*"')
# Größen im Text: „Ø 26 cm“, „26er Springform“, „Springform (26 cm)“
TIN_IN_TEXT = re.compile(
    r"Ø\s*(\d{1,2})\s*cm|(\d{1,2})er[-\s]+(?:Spring)?form|Springform\s*\(?\s*(\d{1,2})\s*cm",
    re.IGNORECASE,
)


def slug_from(text: str) -> str | None:
    """Slug aus einem Link auf ein Rezept von Einfach Backen; sonst None."""
    try:
        parts = urlsplit(text.strip())
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ("https", "http") or host not in RECIPE_HOSTS:
        return None
    match = RECIPE_PATH.fullmatch(parts.path)
    return match.group(1) if match else None


def parse_list(text: str) -> RecipeList:
    """Je Zeile ein Link; leere Zeilen und Zeilen mit „#“ davor zählen nicht."""
    return parse_lines(text, slug_from)


def recipe_url(slug: str) -> str:
    return RECIPE_URL.format(slug=slug)


def _springform(page: str, steps: list[str]) -> int | None:
    """Runde Backform in cm; None ohne Form oder wenn mehrere Größen vorkommen.

    Eine Torte mit zwei Formen lässt sich nicht mit einem Faktor umrechnen.
    """
    in_page = {valid_springform(int(size)) for size in ROUND_TIN.findall(page)} - {None}
    if len(in_page) != 1:
        return None
    in_text = {
        valid_springform(int(next(filter(None, sizes))))
        for step in steps
        for sizes in TIN_IN_TEXT.findall(step)
    } - {None}
    return in_page.pop() if in_text <= in_page else None


def _counts_portions(recipe_yield: object) -> bool:
    values = recipe_yield if isinstance(recipe_yield, list) else [recipe_yield]
    return any(isinstance(value, str) and PORTION_YIELD.search(value) for value in values)


def draft_from_page(slug: str, page: str, categories: Collection[str]) -> dict[str, Any]:
    """Rezeptentwurf aus der Seite; Fehler als `RecipePageError`.

    `scale_servings` sagt dem Import, ob er kleine Rezepte hochrechnen darf: „1 Brot“
    soll nicht zu vier Broten werden.
    """
    data = recipe_data(page)
    title = clean_text(data.get("name"))
    if not title:
        raise RecipePageError("Die Rezeptdaten haben keinen Titel.")
    portions = _counts_portions(data.get("recipeYield"))
    steps = instructions(data.get("recipeInstructions"))
    return {
        "source_id": slug,
        "title": title,
        "servings": servings(data.get("recipeYield")),
        "scale_servings": portions,
        "source_url": recipe_url(slug),
        "category": CATEGORY if CATEGORY in categories else None,
        "total_time": duration(data.get("totalTime")),
        "ingredients": ingredients(data.get("recipeIngredient")),
        "instructions": steps,
        "springform_cm": _springform(page, steps),
        "reference": reference(data.get("nutrition") if portions else None),
    }
