"""Einfach Backen als Quelle für `web/recipe_import.py`: Abruf der Seite und Entwurf.

Den Abruf übernimmt ein `EinfachBackenPages` (im Betrieb
`einfachbacken.EinfachBackenClient`), damit dieses Modul ohne Netzwerk testbar bleibt.
"""

from collections.abc import Collection
from typing import Any, Protocol

from einfachbacken import (
    EinfachBackenError,
    EinfachBackenPageNotReadyError,
    EinfachBackenRecipeMissingError,
)
from modules.importers.einfachbacken_page import draft_from_page
from modules.importers.schema_recipe import RecipePageError
from modules.recipes.models import EINFACHBACKEN_SOURCE
from web.recipe_import import (
    RecipeNotReadyError,
    RecipeSkippedError,
    RecipeSource,
    SourceUnavailableError,
)


class EinfachBackenPages(Protocol):
    """Was der Import braucht; erfüllt von `einfachbacken.EinfachBackenClient`."""

    def recipe_page(self, slug: str) -> str: ...


def einfachbacken_source(client: EinfachBackenPages, categories: Collection[str]) -> RecipeSource:
    def load_draft(slug: str) -> dict[str, Any]:
        try:
            return draft_from_page(slug, client.recipe_page(slug), categories)
        except (EinfachBackenRecipeMissingError, RecipePageError) as error:
            raise RecipeSkippedError(str(error)) from error
        except EinfachBackenPageNotReadyError as error:
            raise RecipeNotReadyError(str(error)) from error
        except EinfachBackenError as error:
            raise SourceUnavailableError(str(error)) from error

    return RecipeSource(EINFACHBACKEN_SOURCE, "Einfach Backen", load_draft)
