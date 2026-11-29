"""Seite „Kellerinventar sichern“: Bestand als ZIP exportieren und einspielen (nur Verwalter).

Das ZIP enthält `inventar.json` und die Fotos. Eingespielt werden ein solches ZIP oder
eine `inventar.json` ohne Fotos (z. B. aus dem bisherigen Claude-Artifact; Fotos dann
per ZIP nachreichen). Der Import ist mehrfach ausführbar und löscht nichts.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

import clock
from db import get_session
from modules.inventory.archive import (
    Archive,
    build_archive,
    import_archive,
    parse_json,
    read_archive,
)
from modules.inventory.exchange import ImportResult, InventoryFileError, export_document
from web.access import require_admin
from web.templating import render

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/settings/inventory", dependencies=[Depends(require_admin)])
SessionDep = Annotated[Session, Depends(get_session)]

# Großzügig für einige hundert Fotos; schützt vor versehentlich gewählten großen Dateien.
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
ZIP_START = b"PK\x03\x04"


def _render(
    request: Request,
    result: ImportResult | None = None,
    problems: list[str] | None = None,
) -> HTMLResponse:
    return render(request, "inventory_admin.html", result=result, problems=problems or [])


@router.get("", response_class=HTMLResponse)
def inventory_admin_page(request: Request) -> HTMLResponse:
    return _render(request)


@router.get("/export")
def inventory_export(request: Request, session: SessionDep) -> Response:
    today = clock.today()
    photo_dir = request.app.state.settings.inventory_photo_dir
    content = build_archive(export_document(session, today), photo_dir)
    filename = f"kellerinventar-{today.isoformat()}.zip"
    return Response(
        content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("", response_class=HTMLResponse)
def inventory_import(
    request: Request, session: SessionDep, file: Annotated[UploadFile, File()]
) -> HTMLResponse:
    # Synchron, damit FastAPI den Import in einem Thread ausführt und die Ports frei bleiben
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        limit = MAX_UPLOAD_BYTES // (1024 * 1024)
        return _render(request, problems=[f"Die Datei ist zu groß (höchstens {limit} MB)."])
    try:
        archive = (
            read_archive(content)
            if content.startswith(ZIP_START)
            else Archive(document=parse_json(content), photos={})
        )
        result = import_archive(session, archive, request.app.state.settings.inventory_photo_dir)
    except InventoryFileError as error:
        session.rollback()
        return _render(request, problems=error.problems)
    session.commit()
    logger.info(
        "Kellerinventar aus %s: %d Kisten, %d Objekte neu, %d Objekte geändert",
        file.filename,
        result.boxes.created,
        result.items.created,
        result.items.updated,
    )
    return _render(request, result=result)
