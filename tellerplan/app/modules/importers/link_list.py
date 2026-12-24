"""Eingegebene Liste von Rezepten (Links oder IDs), je Zeile eines."""

from collections.abc import Callable
from dataclasses import dataclass, field

MAX_SHOWN_LENGTH = 200


@dataclass(frozen=True)
class RecipeList:
    """Erkannte IDs (ohne Doppelte, in Reihenfolge) und unklare Zeilen."""

    recipe_ids: list[str] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)


def parse_lines(text: str, recipe_id_from: Callable[[str], str | None]) -> RecipeList:
    """Leere Zeilen und Zeilen mit „#“ davor zählen nicht."""
    result = RecipeList()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        recipe_id = recipe_id_from(line)
        if recipe_id is None:
            result.invalid.append(line[:MAX_SHOWN_LENGTH])
        elif recipe_id not in result.recipe_ids:
            result.recipe_ids.append(recipe_id)
    return result
