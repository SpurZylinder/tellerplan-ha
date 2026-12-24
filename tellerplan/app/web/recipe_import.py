"""Rezepte einer Quelle per Link oder ID importieren, einzeln oder als Liste.

Gemeinsamer Ablauf für `chefkoch_import` und `einfachbacken_import`. Verbindet Abruf und
`importers` (Antwort → Entwurf → Import); wie `web/cookidoo_fill.py` liegt das außerhalb
der Fachmodule, die kein Netzwerk kennen. Je ID in der Reihenfolge der Liste:

- Schon importiert (gleiche Quelle und ID) → nicht abrufen, das vorhandene Rezept bleibt,
  wie es ist (auch beim Kochen geänderte Schritte und eine umgerechnete Springform).
- Sonst abrufen, gedrosselt auf einen Abruf je `REQUEST_DELAY_SECONDS`, höchstens
  `MAX_REQUESTS_PER_RUN` je Lauf; der Rest kommt beim nächsten Mal dran.
- Nur dieses Rezept geht nicht (`RecipeSkippedError`) → überspringen, mit Grund, weiter.
- Dieses Rezept kommt gerade nicht (`RecipeNotReadyError`) → überspringen, mit Grund; die
  ID bleibt offen, damit ein neuer Versuch sie wieder abruft.
- Quelle nicht erreichbar (`SourceUnavailableError`) → abbrechen; diese und alle
  folgenden IDs bleiben offen.

Alle neuen Entwürfe werden am Ende auf einmal importiert. Ein neues Rezept mit weniger
als `min_servings` Portionen (Option `import_min_servings`) wird danach auf so viele
hochgerechnet, damit es beim Einplanen nicht jedes Mal hochgesetzt werden muss; die Notiz
sagt es. Kuchen mit Springform bleiben, wie die Quelle sie angibt (1 Portion = 1 Kuchen),
ebenso Entwürfe mit `scale_servings: False`. Der Aufrufer schreibt fest.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from modules.importers.link_list import RecipeList
from modules.importers.service import ImportResult, import_drafts
from modules.recipes.models import Recipe
from modules.recipes.service import find_recipe_by_source, scale_to_servings

# Höflich zur Quelle und kurz genug, dass der Ingress-Proxy nicht abbricht
MAX_REQUESTS_PER_RUN = 20
REQUEST_DELAY_SECONDS = 1.0

logger = logging.getLogger(__name__)


class SourceUnavailableError(RuntimeError):
    """Die Quelle ist nicht erreichbar; weitere Abrufe lohnen gerade nicht."""


class RecipeSkippedError(ValueError):
    """Nur dieses Rezept lässt sich nicht importieren."""


class RecipeNotReadyError(RecipeSkippedError):
    """Dieses Rezept kommt gerade nicht; ein späterer Versuch kann klappen."""


@dataclass(frozen=True)
class RecipeSource:
    """Eine Quelle: Schlüssel in der Datenbank, Name für Texte, Abruf samt Entwurf."""

    key: str
    label: str
    # ID → Entwurf; Fehler als `RecipeSkippedError` (auch `RecipeNotReadyError`)
    # oder `SourceUnavailableError`
    load_draft: Callable[[str], dict[str, Any]]


@dataclass(frozen=True)
class RecipeRef:
    """Ein Rezept in Tellerplan, das zu einer ID der Quelle gehört."""

    source_id: str
    recipe_id: int
    title: str
    # Portionen laut Quelle, wenn beim Anlegen hochgerechnet wurde
    scaled_from: float | None = None


@dataclass(frozen=True)
class Skipped:
    source_id: str
    reason: str


@dataclass
class ListImportResult:
    created: list[RecipeRef] = field(default_factory=list)
    existing: list[RecipeRef] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)
    # Nicht geholt (Grenze je Lauf, Seite gerade nicht da, Abbruch);
    # beim nächsten Mal erneut eingeben
    remaining: list[str] = field(default_factory=list)
    error: str | None = None
    imported: ImportResult | None = None


def _ref(source_id: str, recipe: Recipe, scaled_from: float | None = None) -> RecipeRef:
    return RecipeRef(source_id, recipe.id, recipe.title, scaled_from)


def _amount(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _raise_servings(
    session: Session, recipe: Recipe, min_servings: int, label: str
) -> float | None:
    """Neues Rezept auf `min_servings` hochrechnen; liefert die Portionen der Quelle."""
    original = recipe.servings
    if recipe.springform_cm is not None or original >= min_servings:
        return None
    if scale_to_servings(session, recipe, min_servings) is None:
        return None
    hint = f"Bei {label} für {_amount(original)} Portionen, auf {min_servings} hochgerechnet"
    recipe.note = f"{recipe.note} · {hint}" if recipe.note else hint
    return original


def import_recipes(
    session: Session,
    source: RecipeSource,
    recipes: RecipeList,
    min_servings: int,
    sleep: Callable[[float], None] = time.sleep,
) -> ListImportResult:
    """Importiert die IDs der Liste, soweit sie neu sind; siehe Moduldoku."""
    result = ListImportResult(invalid=list(recipes.invalid))
    drafts: list[dict[str, Any]] = []
    requests = 0
    for position, source_id in enumerate(recipes.recipe_ids):
        known = find_recipe_by_source(session, source.key, source_id)
        if known is not None:
            result.existing.append(_ref(source_id, known))
            continue
        if requests >= MAX_REQUESTS_PER_RUN:
            result.remaining.append(source_id)
            continue
        if requests:
            sleep(REQUEST_DELAY_SECONDS)
        requests += 1
        try:
            drafts.append(source.load_draft(source_id))
        except RecipeSkippedError as error:
            result.skipped.append(Skipped(source_id, str(error)))
            if isinstance(error, RecipeNotReadyError):
                result.remaining.append(source_id)
        except SourceUnavailableError as error:
            result.error = str(error)
            result.remaining.extend(recipes.recipe_ids[position:])
            break
    if drafts:
        result.imported = import_drafts(session, source.key, drafts)
        for draft in drafts:
            recipe = find_recipe_by_source(session, source.key, draft["source_id"])
            if recipe is None:
                continue
            scaled_from = None
            if draft.get("scale_servings", True):
                scaled_from = _raise_servings(session, recipe, min_servings, source.label)
            result.created.append(_ref(draft["source_id"], recipe, scaled_from))
    logger.info(
        "Import von %s: %d neu, %d schon vorhanden, %d übersprungen, %d offen",
        source.label,
        len(result.created),
        len(result.existing),
        len(result.skipped),
        len(result.remaining),
    )
    return result
