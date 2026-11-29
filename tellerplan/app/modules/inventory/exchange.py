"""Austauschformat des Kellerinventars (`inventar.json`): einlesen, einspielen, ausgeben.

Format 1 kommt aus dem bisherigen Claude-Artifact (Kisten und Objekte). Format 2 schreibt
Tellerplan beim Export; es ergänzt Regale (`regale`, `kiste.regal`, `objekt.regal`).
Die Feldnamen bleiben deutsch wie im Export.

Der Import ist ein Upsert per `id` und mehrfach ausführbar: Was in der Datei steht, wird
angelegt oder aktualisiert, nichts wird gelöscht. Vor dem Schreiben wird die ganze Datei
geprüft; bei einem Fehler wird nichts geschrieben. Ein leeres `foto` in der Datei lässt
ein vorhandenes Foto stehen (Daten nicht verlieren).
"""

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

import clock
from modules.inventory.models import ID_LENGTH, StorageBox, StorageItem, StorageShelf
from modules.inventory.service import ID_PATTERN, LINK_SCHEME, descendants

IMPORT_VERSIONS = (1, 2)
EXPORT_VERSION = 2
EXPORT_SOURCE = "Tellerplan"
PHOTO_FOLDER = "fotos"
# Fotos im Austauschformat: „fotos/<name>.jpg“, Name wie eine ID (kein Pfad, kein „..“)
PHOTO_PATTERN = re.compile(rf"^{PHOTO_FOLDER}/([a-z0-9][a-z0-9-]*\.jpg)$")


class InventoryFileError(ValueError):
    """Die Datei ist kein gültiges Inventar; `problems` nennt jeden gefundenen Fehler."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class ShelfRecord:
    id: str
    code: str
    name: str
    location: str


@dataclass(frozen=True)
class BoxRecord:
    id: str
    code: str
    name: str
    location: str
    shelf_id: str | None
    # Format 1 kennt keine Regale: dann bleibt eine Zuordnung in Tellerplan unberührt
    has_shelf: bool


@dataclass(frozen=True)
class ItemRecord:
    id: str
    name: str
    quantity: int
    box_id: str | None
    shelf_id: str | None
    parent_id: str | None
    link: str
    note: str
    important: bool
    needs_check: bool
    photo: str  # Dateiname ohne Ordner, leer = keins


@dataclass(frozen=True)
class InventoryDocument:
    shelves: list[ShelfRecord]
    boxes: list[BoxRecord]
    items: list[ItemRecord]

    def photo_names(self) -> list[str]:
        return [item.photo for item in self.items if item.photo]


@dataclass
class Counts:
    created: int = 0
    updated: int = 0
    unchanged: int = 0


@dataclass
class ImportResult:
    shelves: Counts = field(default_factory=Counts)
    boxes: Counts = field(default_factory=Counts)
    items: Counts = field(default_factory=Counts)


# --- Einlesen und prüfen --------------------------------------------------------------


def parse_document(data: object) -> InventoryDocument:
    """Prüft die ganze Datei und liefert ihren Inhalt; sammelt dabei alle Fehler."""
    problems: list[str] = []
    if not isinstance(data, dict):
        raise InventoryFileError(["Die Datei enthält kein Inventar (JSON-Objekt erwartet)."])
    if data.get("schema_version") not in IMPORT_VERSIONS:
        raise InventoryFileError([f"Unbekanntes Format „{data.get('schema_version')}“."])

    shelves = [_shelf(raw, problems) for raw in _list(data, "regale", problems)]
    boxes = [_box(raw, problems) for raw in _list(data, "kisten", problems)]
    items = [_item(raw, problems) for raw in _list(data, "objekte", problems)]
    if problems:
        raise InventoryFileError(problems)

    document = InventoryDocument(shelves=shelves, boxes=boxes, items=items)
    _check_references(document, problems)
    if problems:
        raise InventoryFileError(problems)
    return document


def _list(data: dict[str, Any], key: str, problems: list[str]) -> list[dict[str, Any]]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(entry, dict) for entry in value):
        problems.append(f"„{key}“ ist keine Liste von Einträgen.")
        return []
    return value


def _shelf(raw: dict[str, Any], problems: list[str]) -> ShelfRecord:
    reader = _Reader(raw, "Regal", problems)
    return ShelfRecord(
        id=reader.id(), code=reader.text("code", required=True), name=reader.text("name"),
        location=reader.text("ort"),
    )  # fmt: skip


def _box(raw: dict[str, Any], problems: list[str]) -> BoxRecord:
    reader = _Reader(raw, "Kiste", problems)
    return BoxRecord(
        id=reader.id(), code=reader.text("code", required=True), name=reader.text("name"),
        location=reader.text("ort"), shelf_id=reader.reference("regal"),
        has_shelf="regal" in raw,
    )  # fmt: skip


def _item(raw: dict[str, Any], problems: list[str]) -> ItemRecord:
    reader = _Reader(raw, "Objekt", problems)
    link = reader.text("link")
    if link and not link.startswith(LINK_SCHEME):
        reader.problem(f"Link muss mit {LINK_SCHEME} beginnen")
    return ItemRecord(
        id=reader.id(),
        name=reader.text("name", required=True),
        quantity=reader.quantity(),
        box_id=reader.reference("kiste"),
        shelf_id=reader.reference("regal"),
        parent_id=reader.reference("in"),
        link=link,
        note=reader.text("notiz"),
        important=reader.flag("wichtig"),
        needs_check=reader.flag("pruefen"),
        photo=reader.photo(),
    )


class _Reader:
    """Liest Felder eines Eintrags und merkt sich Fehler mit Bezug auf den Eintrag."""

    def __init__(self, raw: dict[str, Any], kind: str, problems: list[str]) -> None:
        self.raw = raw
        self.problems = problems
        self.label = f"{kind} „{raw.get('id', '?')}“"

    def problem(self, text: str) -> None:
        self.problems.append(f"{self.label}: {text}.")

    def id(self) -> str:
        value = self.raw.get("id")
        if not isinstance(value, str) or len(value) > ID_LENGTH or not ID_PATTERN.match(value):
            self.problem("ungültige ID")
            return ""
        return value

    def text(self, key: str, required: bool = False) -> str:
        value = self.raw.get(key, "")
        if not isinstance(value, str):
            self.problem(f"„{key}“ ist kein Text")
            return ""
        if required and not value.strip():
            self.problem(f"„{key}“ fehlt")
        return value.strip()

    def reference(self, key: str) -> str | None:
        """Verweis auf eine andere ID; leer heißt keiner."""
        return self.text(key) or None

    def quantity(self) -> int:
        value = self.raw.get("anzahl", 1)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            self.problem("„anzahl“ muss eine ganze Zahl ab 1 sein")
            return 1
        return value

    def flag(self, key: str) -> bool:
        value = self.raw.get(key, False)
        if not isinstance(value, bool):
            self.problem(f"„{key}“ ist nicht ja/nein")
            return False
        return value

    def photo(self) -> str:
        value = self.text("foto")
        if not value:
            return ""
        match = PHOTO_PATTERN.match(value)
        if match is None:
            self.problem(f"Foto „{value}“ muss „{PHOTO_FOLDER}/<name>.jpg“ heißen")
            return ""
        return match.group(1)


def _check_references(document: InventoryDocument, problems: list[str]) -> None:
    _check_unique("Regal", [shelf.id for shelf in document.shelves], problems)
    _check_unique("Kiste", [box.id for box in document.boxes], problems)
    _check_unique("Objekt", [item.id for item in document.items], problems)
    _check_unique("Regal-Kürzel", [shelf.code.lower() for shelf in document.shelves], problems)
    _check_unique("Kisten-Kürzel", [box.code.lower() for box in document.boxes], problems)
    items = {item.id: item for item in document.items}
    for item in document.items:
        _check_item_references(item, items, problems)


def _check_item_references(
    item: ItemRecord, items: dict[str, ItemRecord], problems: list[str]
) -> None:
    label = f"Objekt „{item.id}“"
    if (item.box_id is None) == (item.shelf_id is None):
        problems.append(f"{label}: liegt nicht in genau einer Kiste oder einem Regal.")
    if item.parent_id is None:
        return
    parent = items.get(item.parent_id)
    if parent is None:
        problems.append(f"{label}: Behälter „{item.parent_id}“ fehlt in der Datei.")
    elif (parent.box_id, parent.shelf_id) != (item.box_id, item.shelf_id):
        problems.append(f"{label}: Behälter „{parent.id}“ liegt an einem anderen Ort.")
    elif _has_cycle(item, items):
        problems.append(f"{label}: liegt in sich selbst.")


def _has_cycle(item: ItemRecord, items: dict[str, ItemRecord]) -> bool:
    seen = {item.id}
    current = item.parent_id
    while current is not None and current in items:
        if current in seen:
            return True
        seen.add(current)
        current = items[current].parent_id
    return False


def _check_unique(kind: str, values: list[str], problems: list[str]) -> None:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            problems.append(f"{kind} „{value}“ kommt mehrfach vor.")
        seen.add(value)


# --- Einspielen -----------------------------------------------------------------------


def check_against_database(session: Session, document: InventoryDocument) -> None:
    """Verweise müssen in der Datei oder schon in Tellerplan stehen, Kürzel frei sein."""
    problems: list[str] = []
    shelves = {shelf.id for shelf in document.shelves} | set(
        session.scalars(select(StorageShelf.id))
    )
    boxes = {box.id for box in document.boxes} | set(session.scalars(select(StorageBox.id)))
    for box in document.boxes:
        if box.shelf_id is not None and box.shelf_id not in shelves:
            problems.append(f"Kiste „{box.id}“: Regal „{box.shelf_id}“ gibt es nicht.")
    for item in document.items:
        if item.box_id is not None and item.box_id not in boxes:
            problems.append(f"Objekt „{item.id}“: Kiste „{item.box_id}“ gibt es nicht.")
        if item.shelf_id is not None and item.shelf_id not in shelves:
            problems.append(f"Objekt „{item.id}“: Regal „{item.shelf_id}“ gibt es nicht.")
    _check_codes(
        session, StorageShelf, [(shelf.id, shelf.code) for shelf in document.shelves], problems
    )
    _check_codes(session, StorageBox, [(box.id, box.code) for box in document.boxes], problems)
    if problems:
        raise InventoryFileError(problems)


def _check_codes(
    session: Session,
    model: type[StorageShelf] | type[StorageBox],
    records: list[tuple[str, str]],
    problems: list[str],
) -> None:
    taken = {
        code.lower(): record_id for record_id, code in session.execute(select(model.id, model.code))
    }
    for record_id, code in records:
        owner = taken.get(code.lower())
        if owner is not None and owner != record_id:
            problems.append(f"Kürzel {code} gehört in Tellerplan schon zu „{owner}“.")


def import_document(session: Session, document: InventoryDocument) -> ImportResult:
    """Prüft gegen die Datenbank und spielt die Datei ein (Upsert per ID).

    Bei einem Fehler wird nichts geschrieben; die Sitzung committet der Aufrufer.
    """
    check_against_database(session, document)
    result = ImportResult()
    for shelf in document.shelves:
        _upsert(session, StorageShelf, shelf.id, _shelf_fields(shelf), result.shelves)
    for box in document.boxes:
        _upsert(session, StorageBox, box.id, _box_fields(box), result.boxes)
    session.flush()
    for item in _parents_first(document.items):
        _upsert_item(session, item, result.items)
    session.flush()
    _align_contents(session, document)
    return result


def _shelf_fields(shelf: ShelfRecord) -> dict[str, Any]:
    return {"code": shelf.code, "name": shelf.name, "location": shelf.location}


def _box_fields(box: BoxRecord) -> dict[str, Any]:
    fields: dict[str, Any] = {"code": box.code, "name": box.name, "location": box.location}
    if box.has_shelf:
        fields["shelf_id"] = box.shelf_id
    return fields


def _item_fields(item: ItemRecord) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "name": item.name,
        "quantity": item.quantity,
        "box_id": item.box_id,
        "shelf_id": item.shelf_id,
        "parent_id": item.parent_id,
        "link": item.link,
        "note": item.note,
        "important": item.important,
        "needs_check": item.needs_check,
    }
    if item.photo:  # leer lässt ein vorhandenes Foto stehen
        fields["photo"] = item.photo
    return fields


def _upsert(
    session: Session,
    model: type[StorageShelf] | type[StorageBox],
    record_id: str,
    fields: dict[str, Any],
    counts: Counts,
) -> None:
    existing = session.get(model, record_id)
    if existing is None:
        session.add(model(id=record_id, **fields))
        counts.created += 1
    elif _assign(existing, fields):
        counts.updated += 1
    else:
        counts.unchanged += 1


def _upsert_item(session: Session, item: ItemRecord, counts: Counts) -> None:
    fields = _item_fields(item)
    existing = session.get(StorageItem, item.id)
    now = clock.now()
    if existing is None:
        fields.setdefault("photo", "")
        session.add(StorageItem(id=item.id, created_at=now, updated_at=now, **fields))
        counts.created += 1
    elif _assign(existing, fields):
        existing.updated_at = now
        counts.updated += 1
    else:
        counts.unchanged += 1
    session.flush()  # Behälter vor ihrem Inhalt, wegen des Fremdschlüssels


def _assign(record: object, fields: dict[str, Any]) -> bool:
    """Setzt die Felder; True, wenn sich etwas geändert hat."""
    changed = False
    for name, value in fields.items():
        if getattr(record, name) != value:
            setattr(record, name, value)
            changed = True
    return changed


def _parents_first(items: list[ItemRecord]) -> list[ItemRecord]:
    """Reihenfolge, in der jeder Behälter vor seinem Inhalt kommt (Datei ist zyklenfrei)."""
    by_id = {item.id: item for item in items}
    ordered: list[ItemRecord] = []
    placed: set[str] = set()

    def place(item: ItemRecord) -> None:
        if item.id in placed:
            return
        if item.parent_id is not None:
            place(by_id[item.parent_id])
        placed.add(item.id)
        ordered.append(item)

    for item in items:
        place(item)
    return ordered


def _align_contents(session: Session, document: InventoryDocument) -> None:
    """Was nur in Tellerplan in einem importierten Behälter liegt, wandert mit ihm mit."""
    for record in document.items:
        container = session.get(StorageItem, record.id)
        assert container is not None
        for child in descendants(session, container.id):
            child.box_id = container.box_id
            child.shelf_id = container.shelf_id
    session.flush()


# --- Ausgeben -------------------------------------------------------------------------


def export_document(session: Session, exported_on: date) -> dict[str, Any]:
    """Der ganze Bestand im Austauschformat (Format 2); Fotos unter „fotos/“."""
    shelves = session.scalars(select(StorageShelf).order_by(StorageShelf.id))
    boxes = session.scalars(select(StorageBox).order_by(StorageBox.id))
    items = session.scalars(select(StorageItem).order_by(StorageItem.id))
    return {
        "schema_version": EXPORT_VERSION,
        "exportiert_am": exported_on.isoformat(),
        "quelle": EXPORT_SOURCE,
        "regale": [
            {"id": shelf.id, "code": shelf.code, "name": shelf.name, "ort": shelf.location}
            for shelf in shelves
        ],
        "kisten": [
            {
                "id": box.id,
                "code": box.code,
                "name": box.name,
                "ort": box.location,
                "regal": box.shelf_id or "",
            }
            for box in boxes
        ],
        "objekte": [_export_item(item) for item in items],
    }


def _export_item(item: StorageItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "anzahl": item.quantity,
        "kiste": item.box_id or "",
        "regal": item.shelf_id or "",
        "in": item.parent_id or "",
        "link": item.link,
        "notiz": item.note,
        "wichtig": item.important,
        "pruefen": item.needs_check,
        "foto": f"{PHOTO_FOLDER}/{item.photo}" if item.photo else "",
    }
