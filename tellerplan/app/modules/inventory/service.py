"""Regale, Kisten und Gegenstände pflegen, mit den Regeln des Kellerinventars.

Regeln (aus `lager/docs/datenmodell.md`, ergänzt um Regale):

- Ein Gegenstand liegt in genau einer Kiste oder direkt in einem Regal.
- Eine Unterbox (Behälter) liegt am selben Ort wie die Gegenstände in ihr.
- Kein Gegenstand liegt in sich selbst oder in einem eigenen Nachfahren.
- Wandert ein Behälter an einen anderen Ort, wandert sein Inhalt mit.
- Behälter, Kisten und Regale lassen sich nur löschen, wenn sie leer sind.
- Anzahl mindestens 1, Link nur mit `https://`.

Fehler kommen als `InventoryError` mit einer Meldung für die Oberfläche.
"""

import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

import clock
from modules.inventory.models import ID_LENGTH, StorageBox, StorageItem, StorageShelf

# Stabile IDs: klein, Ziffern und Bindestrich, z. B. „k01“ oder „k01-kuehlakkus“
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
LINK_SCHEME = "https://"
# Umschrift für IDs aus Namen; übrige Akzente fallen über die Unicode-Zerlegung weg
TRANSLITERATION = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}


class InventoryError(ValueError):
    """Eine Regel des Inventars ist verletzt; die Meldung ist für die Oberfläche."""


@dataclass(frozen=True)
class Place:
    """Ort eines Gegenstands: eine Kiste oder ein Regal, genau eins von beiden."""

    box_id: str | None = None
    shelf_id: str | None = None

    def __post_init__(self) -> None:
        if (self.box_id is None) == (self.shelf_id is None):
            raise InventoryError("Ein Gegenstand liegt in genau einer Kiste oder einem Regal.")


@dataclass(frozen=True)
class ItemInput:
    """Angaben zu einem Gegenstand. Liegt er in einer Unterbox, ergibt sich der Ort daraus."""

    name: str
    place: Place | None = None
    parent_id: str | None = None
    quantity: int = 1
    link: str = ""
    note: str = ""
    important: bool = False
    needs_check: bool = False


# --- Regale ---------------------------------------------------------------------------


def create_shelf(
    session: Session, shelf_id: str, code: str, name: str = "", location: str = ""
) -> StorageShelf:
    _check_id(shelf_id)
    if session.get(StorageShelf, shelf_id) is not None:
        raise InventoryError(f"Ein Regal mit der ID „{shelf_id}“ gibt es schon.")
    shelf = StorageShelf(
        id=shelf_id,
        code=_free_code(session, StorageShelf, code),
        name=name.strip(),
        location=location.strip(),
    )
    session.add(shelf)
    session.flush()
    return shelf


def update_shelf(
    session: Session, shelf_id: str, code: str, name: str = "", location: str = ""
) -> StorageShelf:
    """Ändert Kürzel, Name und Standort; die ID bleibt (sie steht auf dem Etikett)."""
    shelf = _shelf(session, shelf_id)
    shelf.code = _free_code(session, StorageShelf, code, keep=shelf_id)
    shelf.name = name.strip()
    shelf.location = location.strip()
    session.flush()
    return shelf


def delete_shelf(session: Session, shelf_id: str) -> None:
    shelf = _shelf(session, shelf_id)
    if _count(session, StorageBox.shelf_id == shelf_id, StorageBox):
        raise InventoryError(f"Im Regal {shelf.code} stehen noch Kisten.")
    if _count(session, StorageItem.shelf_id == shelf_id, StorageItem):
        raise InventoryError(f"Im Regal {shelf.code} steht noch etwas.")
    session.delete(shelf)
    session.flush()


# --- Kisten ---------------------------------------------------------------------------


def create_box(
    session: Session,
    box_id: str,
    code: str,
    name: str = "",
    location: str = "",
    shelf_id: str | None = None,
) -> StorageBox:
    _check_id(box_id)
    if session.get(StorageBox, box_id) is not None:
        raise InventoryError(f"Eine Kiste mit der ID „{box_id}“ gibt es schon.")
    if shelf_id is not None:
        _shelf(session, shelf_id)
    box = StorageBox(
        id=box_id,
        code=_free_code(session, StorageBox, code),
        name=name.strip(),
        location=location.strip(),
        shelf_id=shelf_id,
    )
    session.add(box)
    session.flush()
    return box


def update_box(
    session: Session,
    box_id: str,
    code: str,
    name: str = "",
    location: str = "",
    shelf_id: str | None = None,
) -> StorageBox:
    """Ändert Kürzel, Name, Standort und Regal; die ID bleibt (sie steht auf dem Etikett)."""
    box = _box(session, box_id)
    box.code = _free_code(session, StorageBox, code, keep=box_id)
    box.name = name.strip()
    box.location = location.strip()
    assign_box(session, box_id, shelf_id)
    return box


def new_place_id(session: Session, model: type[StorageBox] | type[StorageShelf], code: str) -> str:
    """Freie ID für eine neue Kiste bzw. ein neues Regal aus dem Kürzel („K09“ → „k09“)."""
    base = slug(code)
    if not base:
        raise InventoryError("Das Kürzel braucht Buchstaben oder Ziffern.")
    candidate, number = base, 2
    while session.get(model, candidate) is not None:
        candidate = f"{base}-{number}"
        number += 1
    return candidate


def assign_box(session: Session, box_id: str, shelf_id: str | None) -> StorageBox:
    """Ordnet eine Kiste einem Regal zu (leer = keinem). Der Inhalt hängt an der Kiste."""
    box = _box(session, box_id)
    if shelf_id is not None:
        _shelf(session, shelf_id)
    box.shelf_id = shelf_id
    session.flush()
    return box


def delete_box(session: Session, box_id: str) -> None:
    box = _box(session, box_id)
    if _count(session, StorageItem.box_id == box_id, StorageItem):
        raise InventoryError(f"In der Kiste {box.code} liegt noch etwas.")
    session.delete(box)
    session.flush()


# --- Gegenstände ----------------------------------------------------------------------


def create_item(session: Session, data: ItemInput, item_id: str | None = None) -> StorageItem:
    """Legt einen Gegenstand an; ohne ID entsteht eine aus dem Namen."""
    if item_id is None:
        item_id = new_item_id(session, data.name)
    else:
        _check_id(item_id)
        if session.get(StorageItem, item_id) is not None:
            raise InventoryError(f"Einen Gegenstand mit der ID „{item_id}“ gibt es schon.")
    now = clock.now()
    item = StorageItem(id=item_id, created_at=now, updated_at=now)
    _apply(session, item, data)
    session.add(item)
    session.flush()
    return item


def update_item(session: Session, item_id: str, data: ItemInput) -> StorageItem:
    """Ändert einen Gegenstand; wechselt er den Ort, wandert sein Inhalt mit."""
    item = _item(session, item_id)
    _apply(session, item, data)
    _move_contents(session, item)
    item.updated_at = clock.now()
    session.flush()
    return item


def delete_item(session: Session, item_id: str) -> None:
    item = _item(session, item_id)
    if contents(session, item_id):
        raise InventoryError(f"In „{item.name}“ liegt noch etwas. Erst leeren.")
    session.delete(item)
    session.flush()


def change_quantity(session: Session, item_id: str, delta: int) -> StorageItem:
    """Anzahl um `delta` ändern (Vorrat: +1/−1 Packung); nie unter 1."""
    item = _item(session, item_id)
    if item.quantity + delta < 1:
        raise InventoryError(
            "Die Anzahl muss mindestens 1 sein. Leer? Dann den Gegenstand löschen."
        )
    item.quantity += delta
    item.updated_at = clock.now()
    session.flush()
    return item


def mark_checked(session: Session, item_id: str) -> StorageItem:
    """„Geprüft“: entfernt die Markierung „bitte prüfen“."""
    item = _item(session, item_id)
    item.needs_check = False
    item.updated_at = clock.now()
    session.flush()
    return item


def set_photo(session: Session, item_id: str, photo: str) -> StorageItem:
    """Trägt den Dateinamen des Fotos ein (leer = kein Foto); die Datei legt der Aufrufer ab."""
    item = _item(session, item_id)
    item.photo = photo
    item.updated_at = clock.now()
    session.flush()
    return item


def get_item(session: Session, item_id: str) -> StorageItem:
    return _item(session, item_id)


def contents(session: Session, item_id: str) -> list[StorageItem]:
    """Was direkt in einem Behälter liegt, nach Name."""
    query = select(StorageItem).where(StorageItem.parent_id == item_id)
    return list(session.scalars(query.order_by(StorageItem.name)))


def descendants(session: Session, item_id: str) -> list[StorageItem]:
    """Alles, was in einem Behälter liegt, auch in seinen Unterboxen."""
    found: list[StorageItem] = []
    pending = [item_id]
    while pending:
        children = contents(session, pending.pop())
        found.extend(children)
        pending.extend(child.id for child in children)
    return found


def new_item_id(session: Session, name: str) -> str:
    """Freie ID aus dem Namen („Kühlakkus“ → „kuehlakkus“), bei Bedarf mit Zähler."""
    base = slug(name) or "gegenstand"
    candidate = base
    number = 2
    while session.get(StorageItem, candidate) is not None:
        suffix = f"-{number}"
        candidate = base[: ID_LENGTH - len(suffix)] + suffix
        number += 1
    return candidate


def slug(text: str) -> str:
    lowered = "".join(TRANSLITERATION.get(char, char) for char in text.casefold())
    decomposed = unicodedata.normalize("NFD", lowered)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:ID_LENGTH]


# --- intern ---------------------------------------------------------------------------


def _apply(session: Session, item: StorageItem, data: ItemInput) -> None:
    name = data.name.strip()
    if not name:
        raise InventoryError("Der Name fehlt.")
    if data.quantity < 1:
        raise InventoryError("Die Anzahl muss mindestens 1 sein.")
    link = data.link.strip()
    if link and not link.startswith(LINK_SCHEME):
        raise InventoryError(f"Der Link muss mit {LINK_SCHEME} beginnen.")
    place = _place_for(session, item, data)
    item.name = name
    item.quantity = data.quantity
    item.box_id = place.box_id
    item.shelf_id = place.shelf_id
    item.parent_id = data.parent_id
    item.link = link
    item.note = data.note.strip()
    item.important = data.important
    item.needs_check = data.needs_check


def _place_for(session: Session, item: StorageItem, data: ItemInput) -> Place:
    """Ort des Gegenstands: aus dem Behälter, wenn er in einem liegt, sonst wie angegeben."""
    if data.parent_id is None:
        if data.place is None:
            raise InventoryError("Kiste oder Regal fehlt.")
        _check_place(session, data.place)
        return data.place
    parent = _item(session, data.parent_id)
    _check_not_inside_itself(session, item, parent)
    parent_place = Place(box_id=parent.box_id, shelf_id=parent.shelf_id)
    if data.place is not None and data.place != parent_place:
        raise InventoryError(f"„{parent.name}“ liegt an einem anderen Ort.")
    return parent_place


def _check_not_inside_itself(session: Session, item: StorageItem, parent: StorageItem) -> None:
    if parent.id == item.id or parent.id in {child.id for child in descendants(session, item.id)}:
        raise InventoryError(f"„{item.name}“ kann nicht in sich selbst liegen.")


def _move_contents(session: Session, item: StorageItem) -> None:
    for child in descendants(session, item.id):
        child.box_id = item.box_id
        child.shelf_id = item.shelf_id


def _check_place(session: Session, place: Place) -> None:
    if place.box_id is not None:
        _box(session, place.box_id)
    if place.shelf_id is not None:
        _shelf(session, place.shelf_id)


def _check_id(value: str) -> None:
    if len(value) > ID_LENGTH or not ID_PATTERN.match(value):
        raise InventoryError(
            f"Ungültige ID „{value}“: nur Kleinbuchstaben, Ziffern und Bindestrich."
        )


def _free_code(
    session: Session,
    model: type[StorageBox] | type[StorageShelf],
    code: str,
    keep: str | None = None,
) -> str:
    """Kürzel ohne Groß/klein eindeutig; `keep` ist die ID, die es schon tragen darf."""
    code = code.strip()
    if not code:
        raise InventoryError("Das Kürzel fehlt.")
    taken = func.lower(model.code) == code.lower()
    if keep is not None:
        taken = taken & (model.id != keep)
    if _count(session, taken, model):
        raise InventoryError(f"Das Kürzel {code} ist schon vergeben.")
    return code


def _count(session: Session, condition: ColumnElement[bool], model: type) -> int:
    return session.scalar(select(func.count()).select_from(model).where(condition)) or 0


def _shelf(session: Session, shelf_id: str) -> StorageShelf:
    shelf = session.get(StorageShelf, shelf_id)
    if shelf is None:
        raise InventoryError(f"Regal „{shelf_id}“ gibt es nicht.")
    return shelf


def _box(session: Session, box_id: str) -> StorageBox:
    box = session.get(StorageBox, box_id)
    if box is None:
        raise InventoryError(f"Kiste „{box_id}“ gibt es nicht.")
    return box


def _item(session: Session, item_id: str) -> StorageItem:
    item = session.get(StorageItem, item_id)
    if item is None:
        raise InventoryError(f"Gegenstand „{item_id}“ gibt es nicht.")
    return item
