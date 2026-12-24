"""Abruf von Rezepten bei Chefkoch über die API `api.chefkoch.de/v2/recipes/<ID>`.

Einzige Stelle mit Netzwerkaufrufen an Chefkoch, wie `cookidoo.py` für Cookidoo. Die API
ist inoffiziell, braucht keine Anmeldung und liefert ein Rezept als JSON. Fehler kommen
immer als `ChefkochError` mit einer Meldung für die Oberfläche.

Der Link wird nur aus einer geprüften ID gebaut (nur Ziffern), Weiterleitungen werden
nicht verfolgt, die Größe ist begrenzt, nur Status 200 gilt. Was die Antwort bedeutet,
entscheidet `modules/importers/chefkoch_recipe.py`.

Die Funktionen sind synchron (FastAPI führt synchrone Routen in einem eigenen Thread
aus, dort läuft `asyncio.run`), wie in `cookidoo.py`.
"""

import asyncio
import json
import logging
import re
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

from http_body import read_limited

TIMEOUT_SECONDS = 20
API_URL = "https://api.chefkoch.de/v2/recipes/{recipe_id}"
# Ein Rezept hat rund 10 KB; größere Antworten werden abgelehnt
MAX_RESPONSE_BYTES = 1024 * 1024
RECIPE_ID_PATTERN = re.compile(r"\d{4,20}")
USER_AGENT = "Mozilla/5.0 (Tellerplan, privater Rezeptimport)"
HTTP_OK = 200
HTTP_NOT_FOUND = 404

logger = logging.getLogger(__name__)


class ChefkochError(RuntimeError):
    """Chefkoch ist nicht erreichbar; weitere Abrufe lohnen gerade nicht."""


class ChefkochRecipeMissingError(ChefkochError):
    """Nur dieses Rezept fehlt oder ist unlesbar; die übrigen können klappen."""


class ChefkochClient:
    """Holt einzelne Rezepte als JSON."""

    def recipe(self, recipe_id: str) -> dict[str, Any]:
        """Rezept zur ID; Fehler als `ChefkochError` bzw. `ChefkochRecipeMissingError`."""
        if not RECIPE_ID_PATTERN.fullmatch(recipe_id):
            raise ChefkochRecipeMissingError("Das ist keine Chefkoch-Rezept-ID.")
        try:
            content = asyncio.run(self._fetch(recipe_id))
        except (ClientError, TimeoutError) as error:
            logger.warning("Chefkoch-Rezept %s nicht geladen: %s", recipe_id, type(error).__name__)
            raise ChefkochError("Chefkoch ist gerade nicht erreichbar.") from error
        try:
            data = json.loads(content.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            logger.warning("Chefkoch-Rezept %s unlesbar", recipe_id)
            raise ChefkochRecipeMissingError("Chefkoch liefert unlesbare Rezeptdaten.") from error
        if not isinstance(data, dict):
            raise ChefkochRecipeMissingError("Chefkoch liefert unlesbare Rezeptdaten.")
        return data

    async def _fetch(self, recipe_id: str) -> bytes:
        url = API_URL.format(recipe_id=recipe_id)
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        timeout = ClientTimeout(total=TIMEOUT_SECONDS)
        async with (
            ClientSession(timeout=timeout) as session,
            session.get(url, headers=headers, allow_redirects=False) as response,
        ):
            if response.status == HTTP_NOT_FOUND:
                raise ChefkochRecipeMissingError("Rezept bei Chefkoch nicht gefunden (404).")
            if response.status != HTTP_OK:
                logger.warning("Chefkoch antwortet mit %s", response.status)
                raise ChefkochError(f"Chefkoch antwortet mit Status {response.status}.")
            content = await read_limited(response.content, MAX_RESPONSE_BYTES)
        if content is None:
            raise ChefkochRecipeMissingError("Die Antwort von Chefkoch ist unerwartet groß.")
        return content
