"""Keller pflegen: Gegenstände, Kisten und Regale anlegen, ändern, löschen; Fotos; Vorrat.

Rechte (Entscheidung 5 in docs/Version-0.7.0.md): Gegenstände anlegen, ändern, verschieben,
Foto, Vorrat +/−, „geprüft“ und Kisten einem Regal zuordnen darf jeder freigegebene
Benutzer. Löschen sowie Kisten und Regale anlegen und Kürzel ändern nur Verwalter.

Nach dem Speichern geht es dorthin zurück, wo man herkam (`zurueck`): „“ Übersicht,
„pruefen“ Übersicht mit Filter „zu prüfen“, „kiste:<id>“ bzw. „regal:<id>“.
"""

import logging
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

# `request.form()` liefert Starlettes UploadFile (FastAPIs ist nur eine Unterklasse davon)
from starlette.datastructures import UploadFile

from db import get_session
from modules.inventory.models import StorageBox, StorageItem, StorageShelf
from modules.inventory.photos import PhotoError, delete_photo, prepare_photo, save_photo
from modules.inventory.service import (
    InventoryError,
    ItemInput,
    Place,
    change_quantity,
    create_box,
    create_item,
    create_shelf,
    delete_box,
    delete_item,
    delete_shelf,
    mark_checked,
    new_place_id,
    set_photo,
    update_box,
    update_item,
    update_shelf,
)
from modules.inventory.views import (
    container_choices,
    load_inventory,
    parse_place_key,
    place_choices,
    place_key,
)
from web.access import require_admin
from web.forms import redirect_to
from web.templating import render

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/keller")
SessionDep = Annotated[Session, Depends(get_session)]
TAB = "inventory"

# iPhone-Fotos haben einige MB; großzügig, aber nicht unbegrenzt
MAX_PHOTO_BYTES = 25 * 1024 * 1024
CHECK_BACK = "pruefen"


@dataclass(frozen=True)
class ItemForm:
    """Eingaben des Formulars als Text, damit sie bei einem Fehler stehen bleiben."""

    name: str = ""
    quantity: str = "1"
    place: str = ""
    parent_id: str = ""
    link: str = ""
    note: str = ""
    important: bool = False
    needs_check: bool = False

    @classmethod
    def of(cls, item: StorageItem) -> ItemForm:
        return cls(
            name=item.name,
            quantity=str(item.quantity),
            place=place_key(item.box_id, item.shelf_id),
            parent_id=item.parent_id or "",
            link=item.link,
            note=item.note,
            important=item.important,
            needs_check=item.needs_check,
        )

    def to_input(self) -> ItemInput:
        try:
            quantity = int(self.quantity.strip())
        except ValueError as error:
            raise InventoryError("Anzahl: bitte eine ganze Zahl eingeben.") from error
        parent_id = self.parent_id or None
        place = None  # in einer Unterbox ergibt sich der Ort aus ihr
        if parent_id is None:
            box_id, shelf_id = parse_place_key(self.place)
            if box_id is not None or shelf_id is not None:
                place = Place(box_id=box_id, shelf_id=shelf_id)
        return ItemInput(
            name=self.name,
            place=place,
            parent_id=parent_id,
            quantity=quantity,
            link=self.link,
            note=self.note,
            important=self.important,
            needs_check=self.needs_check,
        )


# --- Zurück -------------------------------------------------------------------------


def _back(request: Request, back: str) -> Response:
    box_id, shelf_id = parse_place_key(back)
    if box_id is not None:
        return redirect_to(request, "box_page", box_id=box_id)
    if shelf_id is not None:
        return redirect_to(request, "shelf_page", shelf_id=shelf_id)
    if back == CHECK_BACK:
        return redirect_to(request, "inventory_page", query={"check": "true"})
    return redirect_to(request, "inventory_page")


# --- Gegenstände --------------------------------------------------------------------


def _render_item(
    request: Request,
    session: Session,
    item: StorageItem | None,
    form: ItemForm,
    back: str,
    error: str | None = None,
) -> HTMLResponse:
    inventory = load_inventory(session)
    boxes, shelves = place_choices(inventory)
    response: HTMLResponse = render(
        request,
        "inventory/item_form.html",
        tab=TAB,
        item=item,
        form=form,
        back=back,
        error=error,
        box_choices=boxes,
        shelf_choices=shelves,
        container_choices=container_choices(
            inventory, form.place, item.id if item else None, form.parent_id or None
        ),
        contents=inventory.nodes[item.id].children if item else [],
    )
    return response


@dataclass(frozen=True)
class ItemSubmission:
    form: ItemForm
    photo: UploadFile | None
    remove_photo: bool
    back: str


async def _read_item_form(request: Request) -> ItemSubmission:
    form = await request.form()
    text = {
        key: str(form.get(key) or "") for key in ("name", "anzahl", "ort", "in", "link", "notiz")
    }
    upload = form.get("foto")
    photo = upload if isinstance(upload, UploadFile) and upload.filename else None
    return ItemSubmission(
        form=ItemForm(
            name=text["name"],
            quantity=text["anzahl"] or "1",
            place=text["ort"],
            parent_id=text["in"],
            link=text["link"],
            note=text["notiz"],
            important=form.get("wichtig") is not None,
            needs_check=form.get("pruefen") is not None,
        ),
        photo=photo,
        remove_photo=form.get("foto_entfernen") is not None,
        back=str(form.get("zurueck") or ""),
    )


def _read_photo(request: Request, upload: UploadFile | None) -> bytes | None:
    """Prüft und verkleinert ein hochgeladenes Foto, bevor etwas gespeichert wird."""
    if upload is None:
        return None
    content = upload.file.read(MAX_PHOTO_BYTES + 1)
    if len(content) > MAX_PHOTO_BYTES:
        raise PhotoError(f"Das Foto ist zu groß (höchstens {MAX_PHOTO_BYTES // 2**20} MB).")
    return prepare_photo(content, request.app.state.settings.inventory_photo_max_px)


def _store_photo(
    request: Request, session: Session, item: StorageItem, jpeg: bytes | None, remove: bool
) -> list[str]:
    """Foto ablegen oder entfernen; liefert Dateien, die nach dem Commit weg können."""
    photo_dir = request.app.state.settings.inventory_photo_dir
    if jpeg is not None:
        set_photo(session, item.id, save_photo(photo_dir, item.id, jpeg))
        return []
    if remove and item.photo:
        old = item.photo
        set_photo(session, item.id, "")
        return [old]
    return []


@router.get("/neu", response_class=HTMLResponse)
def item_new(
    request: Request, session: SessionDep, ort: str = "", zurueck: str = ""
) -> HTMLResponse:
    # „in“ ist in Python ein Schlüsselwort, darum direkt aus der Adresse
    parent_id = request.query_params.get("in", "")
    place = ort
    if parent_id:
        parent = session.get(StorageItem, parent_id)
        if parent is not None:
            place = place_key(parent.box_id, parent.shelf_id)
    form = ItemForm(place=place, parent_id=parent_id)
    return _render_item(request, session, None, form, zurueck)


@router.post("/neu", response_model=None)
async def item_create(request: Request, session: SessionDep) -> Response:
    sent = await _read_item_form(request)
    try:
        jpeg = _read_photo(request, sent.photo)
        item = create_item(session, sent.form.to_input())
        _store_photo(request, session, item, jpeg, remove=False)
    except (InventoryError, PhotoError) as error:
        session.rollback()
        return _render_item(request, session, None, sent.form, sent.back, str(error))
    session.commit()
    logger.info("Keller: Gegenstand %s angelegt", item.id)
    return _back(request, sent.back or place_key(item.box_id, item.shelf_id))


@router.get("/behaelter", response_class=HTMLResponse)
def container_options(
    request: Request, session: SessionDep, ort: str = "", objekt: str = ""
) -> HTMLResponse:
    """Auswahl „liegt in“ für den gewählten Ort (HTMX, beim Wechsel des Orts)."""
    choices = container_choices(load_inventory(session), ort, objekt or None)
    return render(request, "inventory/_container_options.html", choices=choices, selected="")


def _item_or_404(session: Session, item_id: str) -> StorageItem:
    item = session.get(StorageItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Diesen Gegenstand gibt es nicht.")
    return item


@router.get("/objekt/{item_id}", response_class=HTMLResponse)
def item_edit(
    request: Request, session: SessionDep, item_id: str, zurueck: str = ""
) -> HTMLResponse:
    item = _item_or_404(session, item_id)
    return _render_item(request, session, item, ItemForm.of(item), zurueck)


@router.post("/objekt/{item_id}", response_model=None)
async def item_update(request: Request, session: SessionDep, item_id: str) -> Response:
    item = _item_or_404(session, item_id)
    sent = await _read_item_form(request)
    try:
        jpeg = _read_photo(request, sent.photo)
        update_item(session, item_id, sent.form.to_input())
        obsolete = _store_photo(request, session, item, jpeg, sent.remove_photo)
    except (InventoryError, PhotoError) as error:
        session.rollback()
        item = _item_or_404(session, item_id)
        return _render_item(request, session, item, sent.form, sent.back, str(error))
    session.commit()
    for name in obsolete:
        delete_photo(request.app.state.settings.inventory_photo_dir, name)
    return _back(request, sent.back or place_key(item.box_id, item.shelf_id))


@router.post(
    "/objekt/{item_id}/loeschen", response_model=None, dependencies=[Depends(require_admin)]
)
def item_delete(
    request: Request, session: SessionDep, item_id: str, zurueck: Annotated[str, Form()] = ""
) -> Response:
    item = _item_or_404(session, item_id)
    photo = item.photo
    back = zurueck or place_key(item.box_id, item.shelf_id)
    try:
        delete_item(session, item_id)
    except InventoryError as error:
        session.rollback()
        return _render_item(request, session, item, ItemForm.of(item), zurueck, str(error))
    session.commit()
    delete_photo(request.app.state.settings.inventory_photo_dir, photo)
    logger.info("Keller: Gegenstand %s gelöscht", item_id)
    return _back(request, back)


@router.post("/objekt/{item_id}/anzahl", response_model=None)
def item_quantity(
    request: Request,
    session: SessionDep,
    item_id: str,
    delta: Annotated[int, Form()],
    zurueck: Annotated[str, Form()] = "",
) -> Response:
    """Vorrat: eine Packung mehr oder weniger (nie unter 1)."""
    _item_or_404(session, item_id)
    if delta not in (-1, 1):
        raise HTTPException(status_code=400)
    try:
        change_quantity(session, item_id, delta)
    except InventoryError:
        session.rollback()  # bei 1 bleibt es bei 1; der Knopf ist dort ohnehin gesperrt
    else:
        session.commit()
    return _back(request, zurueck)


@router.post("/objekt/{item_id}/geprueft", response_model=None)
def item_checked(
    request: Request, session: SessionDep, item_id: str, zurueck: Annotated[str, Form()] = ""
) -> Response:
    _item_or_404(session, item_id)
    mark_checked(session, item_id)
    session.commit()
    return _back(request, zurueck)


# --- Kisten und Regale --------------------------------------------------------------


@dataclass(frozen=True)
class PlaceForm:
    code: str = ""
    name: str = ""
    location: str = ""
    shelf_id: str = ""


def _render_place(
    request: Request,
    session: Session,
    kind: str,
    record: StorageBox | StorageShelf | None,
    form: PlaceForm,
    error: str | None = None,
) -> HTMLResponse:
    inventory = load_inventory(session)
    shelves = sorted(inventory.shelves.values(), key=lambda shelf: shelf.code.casefold())
    response: HTMLResponse = render(
        request,
        "inventory/place_form.html",
        tab=TAB,
        kind=kind,
        record=record,
        form=form,
        error=error,
        shelves=shelves,
    )
    return response


def _place_form(code: str, name: str, ort: str, regal: str) -> PlaceForm:
    return PlaceForm(code=code.strip(), name=name.strip(), location=ort.strip(), shelf_id=regal)


@router.get("/neue-kiste", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def box_new(request: Request, session: SessionDep, regal: str = "") -> HTMLResponse:
    return _render_place(request, session, "kiste", None, PlaceForm(shelf_id=regal))


@router.post("/neue-kiste", response_model=None, dependencies=[Depends(require_admin)])
def box_create(
    request: Request,
    session: SessionDep,
    code: Annotated[str, Form()] = "",
    name: Annotated[str, Form()] = "",
    ort: Annotated[str, Form()] = "",
    regal: Annotated[str, Form()] = "",
) -> Response:
    form = _place_form(code, name, ort, regal)
    try:
        box = create_box(
            session,
            new_place_id(session, StorageBox, form.code),
            form.code,
            form.name,
            form.location,
            form.shelf_id or None,
        )
    except InventoryError as error:
        session.rollback()
        return _render_place(request, session, "kiste", None, form, str(error))
    session.commit()
    logger.info("Keller: Kiste %s angelegt", box.id)
    return redirect_to(request, "box_page", box_id=box.id)


def _box_or_404(session: Session, box_id: str) -> StorageBox:
    box = session.get(StorageBox, box_id)
    if box is None:
        raise HTTPException(status_code=404, detail="Diese Kiste gibt es nicht.")
    return box


@router.get("/kiste/{box_id}/bearbeiten", response_class=HTMLResponse)
def box_edit(request: Request, session: SessionDep, box_id: str) -> HTMLResponse:
    box = _box_or_404(session, box_id)
    form = PlaceForm(box.code, box.name, box.location, box.shelf_id or "")
    return _render_place(request, session, "kiste", box, form)


@router.post("/kiste/{box_id}/bearbeiten", response_model=None)
def box_update(
    request: Request,
    session: SessionDep,
    box_id: str,
    code: Annotated[str, Form()] = "",
    name: Annotated[str, Form()] = "",
    ort: Annotated[str, Form()] = "",
    regal: Annotated[str, Form()] = "",
) -> Response:
    box = _box_or_404(session, box_id)
    is_admin = _is_admin(request)
    # Das Kürzel steht auf dem Etikett: nur Verwalter ändern es
    form = _place_form(code if is_admin else box.code, name, ort, regal)
    try:
        update_box(session, box_id, form.code, form.name, form.location, form.shelf_id or None)
    except InventoryError as error:
        session.rollback()
        return _render_place(
            request, session, "kiste", _box_or_404(session, box_id), form, str(error)
        )
    session.commit()
    return redirect_to(request, "box_page", box_id=box_id)


@router.post("/kiste/{box_id}/loeschen", response_model=None, dependencies=[Depends(require_admin)])
def box_delete(request: Request, session: SessionDep, box_id: str) -> Response:
    box = _box_or_404(session, box_id)
    try:
        delete_box(session, box_id)
    except InventoryError as error:
        session.rollback()
        form = PlaceForm(box.code, box.name, box.location, box.shelf_id or "")
        return _render_place(request, session, "kiste", box, form, str(error))
    session.commit()
    logger.info("Keller: Kiste %s gelöscht", box_id)
    return redirect_to(request, "inventory_page")


@router.get("/neues-regal", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def shelf_new(request: Request, session: SessionDep) -> HTMLResponse:
    return _render_place(request, session, "regal", None, PlaceForm())


@router.post("/neues-regal", response_model=None, dependencies=[Depends(require_admin)])
def shelf_create(
    request: Request,
    session: SessionDep,
    code: Annotated[str, Form()] = "",
    name: Annotated[str, Form()] = "",
    ort: Annotated[str, Form()] = "",
) -> Response:
    form = _place_form(code, name, ort, "")
    try:
        shelf = create_shelf(
            session,
            new_place_id(session, StorageShelf, form.code),
            form.code,
            form.name,
            form.location,
        )
    except InventoryError as error:
        session.rollback()
        return _render_place(request, session, "regal", None, form, str(error))
    session.commit()
    logger.info("Keller: Regal %s angelegt", shelf.id)
    return redirect_to(request, "shelf_page", shelf_id=shelf.id)


def _shelf_or_404(session: Session, shelf_id: str) -> StorageShelf:
    shelf = session.get(StorageShelf, shelf_id)
    if shelf is None:
        raise HTTPException(status_code=404, detail="Dieses Regal gibt es nicht.")
    return shelf


@router.get(
    "/regal/{shelf_id}/bearbeiten",
    response_class=HTMLResponse,
    dependencies=[Depends(require_admin)],
)
def shelf_edit(request: Request, session: SessionDep, shelf_id: str) -> HTMLResponse:
    shelf = _shelf_or_404(session, shelf_id)
    return _render_place(
        request, session, "regal", shelf, PlaceForm(shelf.code, shelf.name, shelf.location)
    )


@router.post(
    "/regal/{shelf_id}/bearbeiten", response_model=None, dependencies=[Depends(require_admin)]
)
def shelf_update(
    request: Request,
    session: SessionDep,
    shelf_id: str,
    code: Annotated[str, Form()] = "",
    name: Annotated[str, Form()] = "",
    ort: Annotated[str, Form()] = "",
) -> Response:
    _shelf_or_404(session, shelf_id)
    form = _place_form(code, name, ort, "")
    try:
        update_shelf(session, shelf_id, form.code, form.name, form.location)
    except InventoryError as error:
        session.rollback()
        return _render_place(
            request, session, "regal", _shelf_or_404(session, shelf_id), form, str(error)
        )
    session.commit()
    return redirect_to(request, "shelf_page", shelf_id=shelf_id)


@router.post(
    "/regal/{shelf_id}/loeschen", response_model=None, dependencies=[Depends(require_admin)]
)
def shelf_delete(request: Request, session: SessionDep, shelf_id: str) -> Response:
    shelf = _shelf_or_404(session, shelf_id)
    try:
        delete_shelf(session, shelf_id)
    except InventoryError as error:
        session.rollback()
        form = PlaceForm(shelf.code, shelf.name, shelf.location)
        return _render_place(request, session, "regal", shelf, form, str(error))
    session.commit()
    logger.info("Keller: Regal %s gelöscht", shelf_id)
    return redirect_to(request, "inventory_page")


def _is_admin(request: Request) -> bool:
    user: Any = getattr(request.state, "user", None)
    return bool(user is not None and user.is_admin)
