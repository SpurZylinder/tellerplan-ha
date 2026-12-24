"""Rezeptseite von Cookidoo → Rezeptentwurf im Format „tellerplan-recipes“.

Reine Logik ohne Netzwerk: Den Abruf übernimmt `cookidoo.CookidooAccount.recipe_page`.
Gelesen werden die strukturierten Daten der Seite (JSON-LD, schema.org/Recipe), wie in
`tools/cookidoo_fetch.py`; die Zutatenzeilen haben damit dasselbe Format wie beim
Import der Sammlung, und gelernte Zuordnungen greifen genauso.

Regel 2: Der Entwurf liefert Titel, Portionen, Link, Quell-ID und rohe Zutatenzeilen.
Die Nährwerte der Seite (pro Portion) kommen nur als Vergleich (`reference`) mit.

Die Seite gilt als nicht vertrauenswürdig: Texte werden gekürzt, die Zahl der Zeilen
begrenzt, Link und ID kommen vom Aufrufer, nicht aus der Seite.
"""

from typing import Any

from modules.importers.schema_recipe import (
    RecipePageError,
    clean_text,
    duration,
    ingredients,
    recipe_data,
    reference,
    servings,
)


def same_title(first: str, second: str) -> bool:
    """Gleicher Titel, ohne Rücksicht auf Groß-/Kleinschreibung, Satzzeichen und Leerraum."""

    def key(text: str) -> str:
        return "".join(char for char in text.casefold() if char.isalnum())

    return key(first) == key(second)


def draft_from_page(cookidoo_id: str, url: str, page: str) -> dict[str, Any]:
    """Rezeptentwurf aus der Seite; Fehler als `RecipePageError`."""
    data = recipe_data(page)
    title = clean_text(data.get("name"))
    if not title:
        raise RecipePageError("Die Rezeptdaten haben keinen Titel.")
    return {
        "source_id": cookidoo_id,
        "title": title,
        "servings": servings(data.get("recipeYield")),
        "source_url": url,
        "total_time": duration(data.get("totalTime")),
        "ingredients": ingredients(data.get("recipeIngredient")),
        "reference": reference(data.get("nutrition")),
    }
