"""Seite „Importieren“: Rezeptentwürfe oder Lebensmittel als Datei hochladen.

Die Datei sagt selbst, was sie ist („format“): Rezepte aus tools/cookidoo_fetch.py,
Lebensmittel mit Nährwerten aus tools/rewe_fetch.py.

Mit Cookidoo verbunden, füllt „Platzhalter füllen“ die Platzhalter aus „Meine Woche“
direkt von der Rezeptseite, ohne Umweg über den Rechner.

„Rezepte von Chefkoch“ nimmt Links oder IDs entgegen, je Zeile eines (z. B. ein ganzes
Kochbuch), und holt sie über die Chefkoch-API.
"""

import json
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from chefkoch import ChefkochClient
from db import get_session
from modules.foods.importer import (
    FoodImportError,
    FoodImportResult,
    import_foods,
    is_food_document,
)
from modules.importers.chefkoch_recipe import parse_list
from modules.importers.service import ImportFormatError, ImportResult, import_document
from modules.recipes.service import list_placeholders
from web.access import require_admin
from web.chefkoch_import import ChefkochImportResult, ChefkochRecipes, import_chefkoch
from web.cookidoo_fill import FillResult, adopt_servings, fill_placeholders
from web.pages.settings_page import cookidoo_account
from web.templating import render

logger = logging.getLogger(__name__)

# Importe ändern viele Daten auf einmal: nur für Verwalter
router = APIRouter(prefix="/settings/import", dependencies=[Depends(require_admin)])
SessionDep = Annotated[Session, Depends(get_session)]

# Großzügig für einige Tausend Rezepte; schützt vor versehentlich gewählten großen Dateien.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
# Liste für Chefkoch: einige Hundert Links
MAX_LIST_CHARS = 100_000


def chefkoch_client() -> ChefkochRecipes:
    """Zugang zur Chefkoch-API; in Tests ersetzt."""
    return ChefkochClient()


def _render(
    request: Request,
    session: Session,
    result: ImportResult | None = None,
    food_result: FoodImportResult | None = None,
    error: str | None = None,
    adopted: int = 0,
    fill_result: FillResult | None = None,
    chefkoch_result: ChefkochImportResult | None = None,
    chefkoch_text: str = "",
) -> HTMLResponse:
    connected = cookidoo_account(request.app.state.settings).username() is not None
    return render(
        request,
        "imports.html",
        result=result,
        food_result=food_result,
        error=error,
        adopted=adopted,
        fill_result=fill_result,
        chefkoch_result=chefkoch_result,
        chefkoch_text=chefkoch_text,
        min_servings=request.app.state.settings.import_min_servings,
        placeholders=list_placeholders(session) if connected else [],
    )


@router.get("", response_class=HTMLResponse)
def import_page(request: Request, session: SessionDep) -> HTMLResponse:
    return _render(request, session)


@router.post("", response_class=HTMLResponse)
def import_upload(
    request: Request, session: SessionDep, file: Annotated[UploadFile, File()]
) -> HTMLResponse:
    # Synchron, damit FastAPI den Import in einem Thread ausführt und die Ports frei bleiben
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        return _render(request, session, error="Die Datei ist zu groß (höchstens 10 MB).")
    try:
        document = json.loads(content.decode("utf-8"))
    except UnicodeDecodeError, json.JSONDecodeError:
        return _render(request, session, error="Die Datei ist kein gültiges JSON.")

    if is_food_document(document):
        try:
            food_result = import_foods(session, document)
        except FoodImportError as error:
            return _render(request, session, error=str(error))
        session.commit()
        logger.info(
            "Lebensmittel-Import aus %s: %d neu, %d aktualisiert, %d übersprungen",
            file.filename,
            food_result.created,
            food_result.updated,
            len(food_result.skipped),
        )
        return _render(request, session, food_result=food_result)

    try:
        result = import_document(session, document)
    except ImportFormatError as error:
        return _render(request, session, error=str(error))
    adopted = adopt_servings(session, result)
    session.commit()
    logger.info(
        "Rezept-Import aus %s: %d neu, %d aktualisiert, %d von %d Zeilen zugeordnet",
        file.filename,
        result.created,
        result.updated,
        result.matched_lines,
        result.lines,
    )
    return _render(request, session, result=result, adopted=adopted)


@router.post("/placeholders", response_class=HTMLResponse)
def import_placeholders(request: Request, session: SessionDep) -> HTMLResponse:
    """Platzhalter aus „Meine Woche“ von der Rezeptseite in Cookidoo füllen."""
    account = cookidoo_account(request.app.state.settings)
    fill_result = fill_placeholders(session, account, list_placeholders(session))
    session.commit()
    return _render(request, session, fill_result=fill_result)


@router.post("/chefkoch", response_class=HTMLResponse)
def import_chefkoch_list(
    request: Request, session: SessionDep, links: Annotated[str, Form()] = ""
) -> HTMLResponse:
    """Rezepte von Chefkoch per Link oder ID, je Zeile eines; Offenes steht danach im Feld."""
    if len(links) > MAX_LIST_CHARS:
        return _render(request, session, error="Die Liste ist zu lang, bitte in Teilen.")
    recipes = parse_list(links)
    if not recipes.recipe_ids and not recipes.invalid:
        return _render(request, session, error="Bitte mindestens einen Link oder eine ID eingeben.")
    settings = request.app.state.settings
    result = import_chefkoch(
        session,
        chefkoch_client(),
        recipes,
        settings.recipe_categories,
        settings.import_min_servings,
    )
    session.commit()
    return _render(
        request,
        session,
        chefkoch_result=result,
        chefkoch_text="\n".join(result.remaining),
    )
