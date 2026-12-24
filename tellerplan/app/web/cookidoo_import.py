"""Ein einzelnes Cookidoo-Rezept als Quelle für `web/recipe_import.py`.

Die Rezeptseite ist öffentlich, die Kochschritte gibt es nur mit verbundenem Zugang; ohne
ihn kommt das Rezept ohne Schritte (wie beim Füllen der Platzhalter).
"""

from typing import Any

from cookidoo import CookidooError, RecipePageMissingError
from modules.importers.cookidoo_link import CookidooLink
from modules.importers.cookidoo_page import draft_from_page
from modules.importers.schema_recipe import RecipePageError
from modules.recipes.models import COOKIDOO_SOURCE
from web.cookidoo_fill import RecipePages, StepLoader
from web.recipe_import import RecipeSkippedError, RecipeSource, SourceUnavailableError


def cookidoo_source(pages: RecipePages, link: CookidooLink) -> RecipeSource:
    def load_draft(recipe_id: str) -> dict[str, Any]:
        try:
            draft = draft_from_page(recipe_id, link.url, pages.recipe_page(recipe_id))
        except (RecipePageMissingError, RecipePageError) as error:
            raise RecipeSkippedError(str(error)) from error
        except CookidooError as error:
            raise SourceUnavailableError(str(error)) from error
        draft["instructions"] = StepLoader(pages).lines(recipe_id)
        # Portionen von Cookidoo bleiben, wie sie sind (Entscheidung 15 in Version-0.8.0)
        draft["scale_servings"] = False
        return draft

    return RecipeSource(COOKIDOO_SOURCE, "Cookidoo", load_draft)
