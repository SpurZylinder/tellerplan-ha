"""Seite „Rezept aus Link“: ein Rezept von Cookidoo, Chefkoch oder Einfach Backen importieren.

Anders als die Listen unter Einstellungen → Importieren für alle Benutzer und genau ein
Rezept. Die Quelle ergibt sich aus dem Link; danach geht es zum Rezept. Ein schon
importiertes Rezept wird nur geöffnet, ein leerer Platzhalter aus „Meine Woche“ gefüllt.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db import get_session
from modules.importers import chefkoch_recipe, cookidoo_link, einfachbacken_page
from modules.importers.link_list import RecipeList
from modules.recipes.models import COOKIDOO_SOURCE
from modules.recipes.service import find_recipe_by_source
from settings import Settings
from web.chefkoch_import import chefkoch_source
from web.cookidoo_fill import RecipePages, fill_placeholders
from web.cookidoo_import import cookidoo_source
from web.einfachbacken_import import einfachbacken_source
from web.forms import redirect_to
from web.pages import imports
from web.recipe_import import RecipeSource, import_recipes
from web.templating import render

router = APIRouter(prefix="/recipes")
SessionDep = Annotated[Session, Depends(get_session)]

MAX_LINK_LENGTH = 1000
UNKNOWN_LINK = (
    "Das ist kein Link auf ein Rezept von Cookidoo, Chefkoch oder Einfach Backen. "
    "Bitte die Adresse der Rezeptseite aus dem Browser kopieren."
)


def _source_for(settings: Settings, link: str) -> tuple[RecipeSource, str] | None:
    """Quelle und Rezept-ID zum Link; None, wenn keine Quelle passt."""
    categories = settings.recipe_categories
    cookidoo = cookidoo_link.parse_link(link)
    if cookidoo is not None:
        return cookidoo_source(_cookidoo(settings), cookidoo), cookidoo.recipe_id
    chefkoch_id = chefkoch_recipe.recipe_id_from(link)
    if chefkoch_id is not None:
        return chefkoch_source(imports.chefkoch_client(), categories), chefkoch_id
    slug = einfachbacken_page.slug_from(link)
    if slug is not None:
        return einfachbacken_source(imports.einfachbacken_client(), categories), slug
    return None


def _cookidoo(settings: Settings) -> RecipePages:
    return imports.cookidoo_account(settings)


def _fill_placeholder(session: Session, settings: Settings, recipe_id: str) -> str | None:
    """Füllt einen Platzhalter mit dieser Cookidoo-ID; liefert den Grund, wenn es nicht geht."""
    known = find_recipe_by_source(session, COOKIDOO_SOURCE, recipe_id)
    if known is None or not known.is_placeholder:
        return None
    skipped = fill_placeholders(session, _cookidoo(settings), [known]).skipped
    return skipped[0].reason if skipped else None


@router.get("/from-link", response_class=HTMLResponse)
def recipe_link_page(request: Request) -> HTMLResponse:
    return _render(request)


@router.post("/from-link", response_model=None)
def recipe_link_import(
    request: Request, session: SessionDep, link: Annotated[str, Form()] = ""
) -> Response:
    settings: Settings = request.app.state.settings
    link = link.strip()[:MAX_LINK_LENGTH]
    found = _source_for(settings, link)
    if found is None:
        return _render(request, link, UNKNOWN_LINK)
    source, source_id = found
    try:
        result = import_recipes(
            session, source, RecipeList([source_id]), settings.import_min_servings
        )
    except IntegrityError:
        # Zweimal abgeschickt: Die andere Anfrage hat das Rezept inzwischen angelegt
        session.rollback()
        known = find_recipe_by_source(session, source.key, source_id)
        if known is None:
            raise
        return redirect_to(request, "recipe_detail", recipe_id=known.id)
    error = result.error or next((item.reason for item in result.skipped), None)
    if error is None and source.key == COOKIDOO_SOURCE:
        error = _fill_placeholder(session, settings, source_id)
    session.commit()
    if error is not None:
        return _render(request, link, error)
    [recipe] = result.created + result.existing
    return redirect_to(request, "recipe_detail", recipe_id=recipe.recipe_id)


def _render(request: Request, link: str = "", error: str | None = None) -> HTMLResponse:
    return render(
        request,
        "recipes/from_link.html",
        tab="recipes",
        link=link,
        error=error,
        min_servings=request.app.state.settings.import_min_servings,
    )
