"""Chefkoch als Quelle für `web/recipe_import.py`: Abruf über die API und Entwurf.

Den Abruf übernimmt ein `ChefkochRecipes` (im Betrieb `chefkoch.ChefkochClient`), damit
dieses Modul ohne Netzwerk testbar bleibt. Übersprungen wird ein Rezept, das fehlt,
unlesbar ist oder zu Chefkoch Plus gehört.
"""

from collections.abc import Collection
from typing import Any, Protocol

from chefkoch import ChefkochError, ChefkochRecipeMissingError
from modules.importers.chefkoch_recipe import ChefkochRecipeError, draft_from_api
from modules.recipes.models import CHEFKOCH_SOURCE
from web.recipe_import import RecipeSkippedError, RecipeSource, SourceUnavailableError


class ChefkochRecipes(Protocol):
    """Was der Import braucht; erfüllt von `chefkoch.ChefkochClient`."""

    def recipe(self, recipe_id: str) -> dict[str, Any]: ...


def chefkoch_source(client: ChefkochRecipes, categories: Collection[str]) -> RecipeSource:
    def load_draft(recipe_id: str) -> dict[str, Any]:
        try:
            return draft_from_api(recipe_id, client.recipe(recipe_id), categories)
        except (ChefkochRecipeMissingError, ChefkochRecipeError) as error:
            raise RecipeSkippedError(str(error)) from error
        except ChefkochError as error:
            raise SourceUnavailableError(str(error)) from error

    return RecipeSource(CHEFKOCH_SOURCE, "Chefkoch", load_draft)
