"""Tab „Keller“: Übersicht, Suche, Kisten- und Regalansicht, Fotos.

Die Kistenansicht unter `/keller/kiste/<id>` steht auf den QR-Etiketten. Alte Etiketten
zeigen auf `…#k01`; die Übersicht leitet ein solches Sprungziel zur Kiste weiter
(`static/keller.js`).

Suche und Filter laufen auf dem Server; beim Tippen tauscht HTMX nur die Treffer aus.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy.orm import Session

from db import get_session
from modules.inventory.exchange import PHOTO_FOLDER, PHOTO_PATTERN
from modules.inventory.views import Inventory, find, load_inventory, overview
from web.templating import render

router = APIRouter(prefix="/keller")
SessionDep = Annotated[Session, Depends(get_session)]
TAB = "inventory"


def _context(inventory: Inventory, q: str, box: str, check: bool) -> dict[str, object]:
    box_id = box if box in inventory.boxes else None
    searching = bool(q.strip()) or check
    return {
        "q": q,
        "box_filter": box_id,
        "check": check,
        "boxes": sorted(inventory.boxes.values(), key=lambda record: record.code.casefold()),
        "check_count": sum(1 for item in inventory.items.values() if item.needs_check),
        "searching": searching,
        "hits": find(inventory, q, box_id, check) if searching else [],
        "groups": [] if searching or box_id else overview(inventory),
        "single": inventory.summary(inventory.boxes[box_id]) if box_id and not searching else None,
        "empty": not inventory.items and not inventory.boxes and not inventory.shelves,
        # Wohin es nach dem Bearbeiten eines Treffers zurückgeht
        "back": "pruefen" if check else "",
    }


@router.get("", response_class=HTMLResponse)
def inventory_page(
    request: Request, session: SessionDep, q: str = "", box: str = "", check: bool = False
) -> HTMLResponse:
    context = _context(load_inventory(session), q, box, check)
    return render(request, "inventory/overview.html", tab=TAB, **context)


@router.get("/results", response_class=HTMLResponse)
def inventory_results(
    request: Request, session: SessionDep, q: str = "", box: str = "", check: bool = False
) -> HTMLResponse:
    context = _context(load_inventory(session), q, box, check)
    return render(request, "inventory/_results.html", **context)


@router.get("/kiste/{box_id}", response_class=HTMLResponse)
def box_page(request: Request, session: SessionDep, box_id: str) -> HTMLResponse:
    inventory = load_inventory(session)
    box = inventory.boxes.get(box_id)
    if box is None:
        raise HTTPException(status_code=404, detail="Diese Kiste gibt es nicht.")
    shelf = inventory.shelves.get(box.shelf_id) if box.shelf_id else None
    return render(
        request, "inventory/box.html", tab=TAB, summary=inventory.summary(box), shelf=shelf
    )


@router.get("/regal/{shelf_id}", response_class=HTMLResponse)
def shelf_page(request: Request, session: SessionDep, shelf_id: str) -> HTMLResponse:
    inventory = load_inventory(session)
    shelf = inventory.shelves.get(shelf_id)
    if shelf is None:
        raise HTTPException(status_code=404, detail="Dieses Regal gibt es nicht.")
    boxes = sorted(inventory.boxes_on_shelf(shelf_id), key=lambda box: box.code.casefold())
    return render(
        request,
        "inventory/shelf.html",
        tab=TAB,
        shelf=shelf,
        boxes=[inventory.summary(box) for box in boxes],
        items=inventory.roots_on_shelf(shelf_id),
    )


@router.get("/fotos/{photo}")
def inventory_photo(request: Request, photo: str) -> FileResponse:
    # Nur gültige Dateinamen, nie ein Pfad: verhindert Zugriff außerhalb des Fotoordners
    if PHOTO_PATTERN.match(f"{PHOTO_FOLDER}/{photo}") is None:
        raise HTTPException(status_code=404)
    path = request.app.state.settings.inventory_photo_dir / photo
    if not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/jpeg")
