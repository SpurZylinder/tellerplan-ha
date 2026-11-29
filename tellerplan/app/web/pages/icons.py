"""App-Symbole unter den festen Adressen im Wurzelverzeichnis.

Safari liest das Symbol aus `<link rel="apple-touch-icon">`. Andere Browser (z. B.
Firefox auf dem iPhone) fragen beim Ablegen auf dem Home-Bildschirm nur die üblichen
Adressen `/apple-touch-icon.png` und `/favicon.ico` ab; ohne Antwort zeigt iOS einen
Buchstaben auf schwarzem Grund. Diese Adressen brauchen keine Anmeldung, wie `/static`.
"""

from fastapi import APIRouter
from fastapi.responses import FileResponse

from web.templating import STATIC_DIR

router = APIRouter()

TOUCH_ICON = "icon-180.png"
FAVICON = "icon-192.png"


@router.get("/apple-touch-icon.png", include_in_schema=False)
@router.get("/apple-touch-icon-precomposed.png", include_in_schema=False)
def apple_touch_icon() -> FileResponse:
    return FileResponse(STATIC_DIR / TOUCH_ICON, media_type="image/png")


@router.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    # PNG unter .ico: nehmen alle gängigen Browser an
    return FileResponse(STATIC_DIR / FAVICON, media_type="image/png")
