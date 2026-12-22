"""Rezepte von Chefkoch per Link oder ID importieren, einzeln oder als Liste (Kochbuch).

Verbindet `chefkoch` (Abruf) mit `importers` (Antwort → Entwurf → Import); wie
`web/cookidoo_fill.py` liegt das außerhalb der Fachmodule, die kein Netzwerk kennen.
Den Abruf übernimmt ein `ChefkochRecipes` (im Betrieb `chefkoch.ChefkochClient`), damit
dieses Modul ohne Netzwerk testbar bleibt. Ablauf je ID in der Reihenfolge der Liste:

- Schon importiert (gleiche Quelle und ID) → nicht abrufen, das vorhandene Rezept bleibt,
  wie es ist (auch beim Kochen geänderte Schritte und eine umgerechnete Springform).
- Sonst abrufen, gedrosselt auf einen Abruf je `REQUEST_DELAY_SECONDS`, höchstens
  `MAX_REQUESTS_PER_RUN` je Lauf; der Rest kommt beim nächsten Mal dran.
- Rezept fehlt, ist unlesbar oder ein Plus-Rezept → überspringen, mit Grund, weiter.
- Chefkoch nicht erreichbar → abbrechen; diese und alle folgenden IDs bleiben offen.

Alle neuen Entwürfe werden am Ende auf einmal importiert. Ein neues Rezept mit weniger
als `min_servings` Portionen (Option `import_min_servings`) wird danach auf so viele
hochgerechnet, damit es beim Einplanen nicht jedes Mal hochgesetzt werden muss; die Notiz
sagt es. Kuchen mit Springform bleiben, wie Chefkoch sie angibt (1 Portion = 1 Kuchen).
Der Aufrufer schreibt fest.
"""

import logging
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy.orm import Session

from chefkoch import ChefkochError, ChefkochRecipeMissingError
from modules.importers.chefkoch_recipe import ChefkochRecipeError, RecipeList, draft_from_api
from modules.importers.service import ImportResult, import_drafts
from modules.recipes.models import CHEFKOCH_SOURCE, Recipe
from modules.recipes.service import find_recipe_by_source, scale_to_servings

# Höflich zu Chefkoch und kurz genug, dass der Ingress-Proxy nicht abbricht
MAX_REQUESTS_PER_RUN = 20
REQUEST_DELAY_SECONDS = 1.0

logger = logging.getLogger(__name__)


class ChefkochRecipes(Protocol):
    """Was der Import braucht; erfüllt von `chefkoch.ChefkochClient`."""

    def recipe(self, recipe_id: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class RecipeRef:
    """Ein Rezept in Tellerplan, das zu einer Chefkoch-ID gehört."""

    chefkoch_id: str
    recipe_id: int
    title: str
    # Portionen laut Chefkoch, wenn beim Anlegen hochgerechnet wurde
    scaled_from: float | None = None


@dataclass(frozen=True)
class Skipped:
    chefkoch_id: str
    reason: str


@dataclass
class ChefkochImportResult:
    created: list[RecipeRef] = field(default_factory=list)
    existing: list[RecipeRef] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)
    # Nicht abgerufen (Grenze je Lauf oder Abbruch); beim nächsten Mal erneut eingeben
    remaining: list[str] = field(default_factory=list)
    error: str | None = None
    imported: ImportResult | None = None


def _ref(chefkoch_id: str, recipe: Recipe, scaled_from: float | None = None) -> RecipeRef:
    return RecipeRef(chefkoch_id, recipe.id, recipe.title, scaled_from)


def _amount(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _raise_servings(session: Session, recipe: Recipe, min_servings: int) -> float | None:
    """Neues Rezept auf `min_servings` hochrechnen; liefert die Portionen von Chefkoch."""
    original = recipe.servings
    if recipe.springform_cm is not None or original >= min_servings:
        return None
    if scale_to_servings(session, recipe, min_servings) is None:
        return None
    hint = f"Bei Chefkoch für {_amount(original)} Portionen, auf {min_servings} hochgerechnet"
    recipe.note = f"{recipe.note} · {hint}" if recipe.note else hint
    return original


def import_chefkoch(
    session: Session,
    client: ChefkochRecipes,
    recipes: RecipeList,
    categories: Collection[str],
    min_servings: int,
    sleep: Callable[[float], None] = time.sleep,
) -> ChefkochImportResult:
    """Importiert die IDs der Liste, soweit sie neu sind; siehe Moduldoku."""
    result = ChefkochImportResult(invalid=list(recipes.invalid))
    drafts: list[dict[str, Any]] = []
    requests = 0
    for position, chefkoch_id in enumerate(recipes.recipe_ids):
        known = find_recipe_by_source(session, CHEFKOCH_SOURCE, chefkoch_id)
        if known is not None:
            result.existing.append(_ref(chefkoch_id, known))
            continue
        if requests >= MAX_REQUESTS_PER_RUN:
            result.remaining.append(chefkoch_id)
            continue
        if requests:
            sleep(REQUEST_DELAY_SECONDS)
        requests += 1
        try:
            drafts.append(draft_from_api(chefkoch_id, client.recipe(chefkoch_id), categories))
        except (ChefkochRecipeMissingError, ChefkochRecipeError) as error:
            result.skipped.append(Skipped(chefkoch_id, str(error)))
        except ChefkochError as error:
            result.error = str(error)
            result.remaining.extend(recipes.recipe_ids[position:])
            break
    if drafts:
        result.imported = import_drafts(session, CHEFKOCH_SOURCE, drafts)
        for draft in drafts:
            recipe = find_recipe_by_source(session, CHEFKOCH_SOURCE, draft["source_id"])
            if recipe is not None:
                scaled_from = _raise_servings(session, recipe, min_servings)
                result.created.append(_ref(draft["source_id"], recipe, scaled_from))
    logger.info(
        "Chefkoch-Import: %d neu, %d schon vorhanden, %d übersprungen, %d offen",
        len(result.created),
        len(result.existing),
        len(result.skipped),
        len(result.remaining),
    )
    return result
