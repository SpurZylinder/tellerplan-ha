"""Abruf von Rezeptseiten bei Einfach Backen (`www.einfachbacken.de/rezepte/<slug>`).

Einzige Stelle mit Netzwerkaufrufen an Einfach Backen, wie `chefkoch.py` für Chefkoch.
Fehler kommen immer als `EinfachBackenError` mit einer Meldung für die Oberfläche.

Der Link wird nur aus einem geprüften Slug gebaut, Weiterleitungen werden nicht verfolgt,
die Größe ist begrenzt, nur Status 200 gilt. Was die Seite bedeutet, entscheidet
`modules/importers/einfachbacken_page.py`.
"""

import asyncio
import logging
import re

from aiohttp import ClientError, ClientSession, ClientTimeout

from http_body import read_limited

TIMEOUT_SECONDS = 20
PAGE_URL = "https://www.einfachbacken.de/rezepte/{slug}"
# Eine Rezeptseite hat rund 900 KB; deutlich größere Antworten werden abgelehnt
MAX_PAGE_BYTES = 3 * 1024 * 1024
SLUG_PATTERN = re.compile(r"(?=.{1,100}$)[a-z0-9]+(?:-+[a-z0-9]+)*")
USER_AGENT = "Mozilla/5.0 (Tellerplan, privater Rezeptimport)"
HTTP_OK = 200
HTTP_NOT_FOUND = 404
HTTP_GONE = 410
HTTP_REDIRECTS = (301, 302, 307, 308)
# Steht im Titel der echten Fehlerseite. Zeitweise antwortet der Server für jeden Link,
# auch für vorhandene Rezepte, mit 404 und einer leeren Seite ohne diesen Text (Befund B5).
NOT_FOUND_TEXT = "Seite wurde nicht gefunden"

logger = logging.getLogger(__name__)


class EinfachBackenError(RuntimeError):
    """Einfach Backen ist nicht erreichbar; weitere Abrufe lohnen gerade nicht."""


class EinfachBackenRecipeMissingError(EinfachBackenError):
    """Nur dieses Rezept fehlt oder ist unlesbar; die übrigen können klappen."""


class EinfachBackenPageNotReadyError(EinfachBackenError):
    """Die Seite kommt gerade nicht, ob es das Rezept gibt, ist offen; später erneut versuchen."""


class EinfachBackenClient:
    """Holt einzelne Rezeptseiten als HTML."""

    def recipe_page(self, slug: str) -> str:
        """Seite zum Slug; Fehler als `EinfachBackenError` bzw. `…RecipeMissingError`."""
        if not SLUG_PATTERN.fullmatch(slug):
            raise EinfachBackenRecipeMissingError("Das ist kein Rezept von Einfach Backen.")
        try:
            return asyncio.run(self._fetch(slug)).decode("utf-8")
        except (ClientError, TimeoutError) as error:
            logger.warning("Einfach-Backen-Rezept nicht geladen: %s", type(error).__name__)
            raise EinfachBackenError("Einfach Backen ist gerade nicht erreichbar.") from error
        except UnicodeDecodeError as error:
            raise EinfachBackenRecipeMissingError("Die Rezeptseite ist unlesbar.") from error

    async def _fetch(self, slug: str) -> bytes:
        headers = {"User-Agent": USER_AGENT, "Accept": "text/html"}
        timeout = ClientTimeout(total=TIMEOUT_SECONDS)
        async with (
            ClientSession(timeout=timeout) as session,
            session.get(
                PAGE_URL.format(slug=slug), headers=headers, allow_redirects=False
            ) as response,
        ):
            if response.status == HTTP_NOT_FOUND:
                body = await read_limited(response.content, MAX_PAGE_BYTES) or b""
                if NOT_FOUND_TEXT.encode() not in body:
                    logger.warning("Einfach Backen liefert 404 ohne Fehlerseite")
                    raise EinfachBackenPageNotReadyError(
                        "Einfach Backen liefert die Seite gerade nicht. Bitte später noch "
                        "einmal versuchen."
                    )
            if response.status in (HTTP_NOT_FOUND, HTTP_GONE):
                raise EinfachBackenRecipeMissingError(
                    f"Rezept bei Einfach Backen nicht gefunden ({response.status})."
                )
            if response.status in HTTP_REDIRECTS:
                raise EinfachBackenRecipeMissingError(
                    "Das Rezept hat einen neuen Link. Bitte im Browser öffnen und den Link "
                    "von dort einfügen."
                )
            if response.status != HTTP_OK:
                logger.warning("Einfach Backen antwortet mit %s", response.status)
                raise EinfachBackenError(f"Einfach Backen antwortet mit Status {response.status}.")
            content = await read_limited(response.content, MAX_PAGE_BYTES)
        if content is None:
            raise EinfachBackenRecipeMissingError("Die Rezeptseite ist unerwartet groß.")
        return content
