"""Import von Rezeptentwürfen im Format „tellerplan-recipes“ (z. B. aus tools/cookidoo_fetch.py).

Regel 2: Ein Entwurf liefert Titel, Portionen, Link, Quell-ID, rohe Zutatenzeilen und
Kochschritte (`instructions`, optional, eine Liste von Zeilen), nie Nährwerte. Werte der
Quelle kommen nur als Vergleich (`reference`) mit. Optional nennt `springform_cm` die
Springform der Quelle; die Mengen bleiben so, wie die Quelle sie angibt.

Ein Rezept mit derselben Quelle und Quell-ID wird nicht doppelt angelegt. Bei einem
erneuten Import werden Titel, Portionen, Link, Notiz und Vergleichswerte aktualisiert;
Zutaten, Kochschritte, eine schon gesetzte Kategorie und Springform bleiben, damit von Hand
Gepflegtes nicht verloren geht. Nur ein Rezept ganz ohne Zutaten (Platzhalter aus dem
Cookidoo-Kalender) bekommt beim Import seine Zutatenzeilen, nur eines ohne Kochschritte
seine Schritte. Beim Kochen überarbeitete Schritte überschreibt ein Import nie.
"""

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from modules.importers.line_parser import parse_line
from modules.recipes.matching import add_parsed_ingredient
from modules.recipes.models import Recipe
from modules.recipes.service import (
    RecipeInput,
    create_recipe,
    find_recipe_by_source,
    has_no_nutrients,
    resolved_food,
    set_reference,
    update_recipe,
    valid_springform,
)

FORMAT = "tellerplan-recipes"
FORMAT_VERSION = 1
# Fehlt die Portionenzahl in der Quelle, gilt das Rezept als eine Portion.
FALLBACK_SERVINGS = 1.0
REFERENCE_FIELDS = {
    "kcal": "kcal_per_serving",
    "protein_g": "protein_g_per_serving",
    "fat_g": "fat_g_per_serving",
    "carbs_g": "carbs_g_per_serving",
}
# Sammelkategorien der Quelle → Kategorie der Auswahl (siehe Migration 0013)
CATEGORY_NAMES = {"Snack/Beilage": "Snack", "Grundrezept/Getränk": "Grundrezept"}


class ImportFormatError(ValueError):
    """Die Datei ist kein gültiger Rezeptexport für Tellerplan."""


@dataclass(frozen=True)
class FilledPlaceholder:
    """Ein Platzhalter, den der Import mit Zutaten gefüllt hat."""

    recipe_id: int
    # Standardportionen vorher; mit ihnen wurde der Platzhalter eingeplant
    old_servings: float


@dataclass(frozen=True)
class ImportResult:
    created: int
    updated: int
    lines: int
    matched_lines: int
    filled: list[FilledPlaceholder] = field(default_factory=list)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ImportFormatError(message)


def _recipes(document: object) -> tuple[str, list[dict[str, Any]]]:
    _require(isinstance(document, dict), "Die Datei enthält kein JSON-Objekt.")
    assert isinstance(document, dict)
    _require(document.get("format") == FORMAT, f"Unbekanntes Format, erwartet „{FORMAT}“.")
    _require(document.get("version") == FORMAT_VERSION, "Diese Version wird nicht unterstützt.")
    source = document.get("source")
    _require(isinstance(source, str) and bool(source), "Die Quelle fehlt.")
    recipes = document.get("recipes")
    _require(isinstance(recipes, list), "Die Rezeptliste fehlt.")
    for draft in recipes:
        _require(isinstance(draft, dict), "Ein Rezept ist kein JSON-Objekt.")
        _require(isinstance(draft.get("source_id"), str), "Ein Rezept hat keine Quell-ID.")
        _require(
            isinstance(draft.get("title"), str), f"Rezept {draft.get('source_id')}: Titel fehlt."
        )
    return str(source), recipes


def _servings(value: object) -> float:
    if isinstance(value, int | float) and value > 0:
        return float(value)
    return FALLBACK_SERVINGS


def _category(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return CATEGORY_NAMES.get(value.strip(), value.strip())


def _note(draft: dict[str, Any]) -> str | None:
    parts = []
    if draft.get("total_time"):
        parts.append(f"Gesamtzeit {draft['total_time']}")
    if draft.get("note"):
        parts.append(str(draft["note"]))
    return " · ".join(parts) or None


def _instructions(value: object) -> str | None:
    """Kochschritte des Entwurfs als Text, ein Schritt pro Zeile; leer → None."""
    if not isinstance(value, list):
        return None
    lines = [" ".join(line.split()) for line in value if isinstance(line, str)]
    return "\n".join(line for line in lines if line) or None


def _recipe_input(draft: dict[str, Any]) -> RecipeInput:
    return RecipeInput(
        title=draft["title"].strip(),
        servings=_servings(draft.get("servings")),
        category=_category(draft.get("category")),
        source_url=draft.get("source_url") or None,
        note=_note(draft),
        instructions=_instructions(draft.get("instructions")),
        springform_cm=valid_springform(draft.get("springform_cm")),
    )


def _reference(draft: dict[str, Any]) -> dict[str, float | None]:
    reference = draft.get("reference") or {}
    values: dict[str, float | None] = {}
    for name, key in REFERENCE_FIELDS.items():
        value = reference.get(key) if isinstance(reference, dict) else None
        values[name] = float(value) if isinstance(value, int | float) else None
    return values


def _add_lines(session: Session, recipe: Recipe, lines: object) -> None:
    for line in lines if isinstance(lines, list) else []:
        if not isinstance(line, str) or not line.strip():
            continue
        parsed = parse_line(line)
        add_parsed_ingredient(
            session, recipe, line.strip(), parsed.name, parsed.quantity, parsed.unit
        )


def import_document(session: Session, document: object) -> ImportResult:
    """Legt neue Rezepte an oder aktualisiert vorhandene; der Aufrufer schreibt fest."""
    source, drafts = _recipes(document)
    created = updated = 0
    touched: list[Recipe] = []
    filled: list[FilledPlaceholder] = []
    for draft in drafts:
        recipe = find_recipe_by_source(session, source, draft["source_id"])
        if recipe is None:
            recipe = create_recipe(session, _recipe_input(draft))
            recipe.source = source
            recipe.source_id = draft["source_id"]
            _add_lines(session, recipe, draft.get("ingredients"))
            created += 1
        else:
            empty, old_servings = not recipe.ingredients, recipe.servings
            update_recipe(session, recipe, _with_instructions(recipe, _recipe_input(draft)))
            # Platzhalter aus dem Cookidoo-Kalender bekommen jetzt ihre Zutaten;
            # vorhandene Zutaten und Zuordnungen bleiben unangetastet
            if empty:
                _add_lines(session, recipe, draft.get("ingredients"))
                filled.append(FilledPlaceholder(recipe.id, old_servings))
            updated += 1
        set_reference(session, recipe, _reference(draft))
        touched.append(recipe)
    lines = [ingredient for recipe in touched for ingredient in recipe.ingredients]
    return ImportResult(
        created=created,
        updated=updated,
        lines=len(lines),
        matched_lines=sum(
            1 for line in lines if resolved_food(line) is not None or has_no_nutrients(line)
        ),
        filled=filled,
    )


def import_drafts(session: Session, source: str, drafts: list[dict[str, Any]]) -> ImportResult:
    """Einzelne Entwürfe einer Quelle, z. B. aus `cookidoo_page.draft_from_page`."""
    document = {"format": FORMAT, "version": FORMAT_VERSION, "source": source, "recipes": drafts}
    return import_document(session, document)


def fill_missing_instructions(recipe: Recipe, lines: list[str]) -> bool:
    """Setzt Kochschritte nur, wenn das Rezept noch keine hat; True, wenn gesetzt.

    Für das Nachholen bei vorhandenen Rezepten: ändert nichts außer `instructions`.
    """
    text = _instructions(lines)
    if has_instructions(recipe) or text is None:
        return False
    recipe.instructions = text
    return True


def has_instructions(recipe: Recipe) -> bool:
    """Hat das Rezept schon Kochschritte (nicht nur Leerraum)?"""
    return bool((recipe.instructions or "").strip())


def _with_instructions(recipe: Recipe, data: RecipeInput) -> RecipeInput:
    """Vorhandene Kochschritte, Kategorien und Springform überstehen einen erneuten Import.

    Fehlen dem Rezept die Schritte, kommen sie aus dem Entwurf (Entscheidung 1 in
    Version-0.8.0): Schritte, die beim Kochen überarbeitet wurden, bleiben immer.
    Ein auf eine andere Springform umgerechnetes Rezept behält seine Portionen, sonst
    stimmten die Nährwerte pro Portion nicht mehr.
    """
    # Umgerechnet (Springform): Die Mengen sind unsere, die Portionen der Quelle passen nicht
    rescaled = recipe.springform_source_cm is not None
    return RecipeInput(
        title=data.title,
        servings=recipe.servings if rescaled else data.servings,
        category=recipe.category or data.category,
        source_url=data.source_url,
        note=data.note,
        instructions=recipe.instructions if has_instructions(recipe) else data.instructions,
        # Eine Form am Rezept (womöglich schon umgerechnet) bleibt; die Mengen passen zu ihr
        springform_cm=recipe.springform_cm or data.springform_cm,
    )
