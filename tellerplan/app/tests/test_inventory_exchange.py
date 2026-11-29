"""Kellerinventar (0.7.0, L2): Austauschformat, Import als Upsert, Export, ZIP mit Fotos."""

import copy
import io
import json
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from modules.inventory import archive as archive_module
from modules.inventory.archive import Archive, build_archive, import_archive, read_archive
from modules.inventory.exchange import (
    ImportResult,
    InventoryFileError,
    export_document,
    import_document,
    parse_document,
)
from modules.inventory.models import StorageBox, StorageItem
from modules.inventory.service import ItemInput, Place, assign_box, create_item, create_shelf

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 32
LAMP_PHOTO = {"k02-lampe.jpg": JPEG}

# Erfundener kleiner Bestand im Format 1 (wie aus dem Claude-Artifact)
FORMAT_1: dict[str, Any] = {
    "schema_version": 1,
    "exportiert_am": "2026-11-29",
    "quelle": "Test",
    "kisten": [
        {"id": "k01", "code": "K01", "name": "Küche", "ort": ""},
        {"id": "k02", "code": "K02", "name": "Werkzeug", "ort": "hinten"},
    ],
    "objekte": [
        {"id": "k01-akkus", "name": "Kühlakkus", "anzahl": 4, "kiste": "k01", "in": "",
         "link": "", "notiz": "blau", "wichtig": False, "pruefen": False, "foto": "",
         "bild_asset_id": "egal"},
        {"id": "k01-karton", "name": "Karton", "anzahl": 1, "kiste": "k01", "in": "",
         "link": "", "notiz": "", "wichtig": False, "pruefen": False, "foto": "",
         "bild_asset_id": ""},
        {"id": "k01-kerzen", "name": "Kerzen", "anzahl": 10, "kiste": "k01",
         "in": "k01-karton", "link": "https://example.test/kerze", "notiz": "",
         "wichtig": True, "pruefen": True, "foto": "", "bild_asset_id": ""},
        {"id": "k02-lampe", "name": "Lampe H7", "anzahl": 1, "kiste": "k02", "in": "",
         "link": "", "notiz": "", "wichtig": False, "pruefen": False,
         "foto": "fotos/k02-lampe.jpg", "bild_asset_id": "x"},
    ],
}  # fmt: skip


def _document(**changes: Any) -> dict[str, Any]:
    document = copy.deepcopy(FORMAT_1)
    document.update(changes)
    return document


def _objects(*changes: tuple[int, dict[str, Any]]) -> dict[str, Any]:
    document = _document()
    for index, fields in changes:
        document["objekte"][index].update(fields)
    return document


def _zip(document: object, files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("inventar.json", json.dumps(document))
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _zip_without_document() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("anderes.json", "{}")
    return buffer.getvalue()


@pytest.fixture
def photo_dir(tmp_path: Path) -> Path:
    return tmp_path / "inventory_photos"


def _import(
    session: Session, photo_dir: Path, document: object, photos: dict[str, bytes] | None = None
) -> ImportResult:
    return import_archive(session, Archive(document=document, photos=photos or {}), photo_dir)


# --- Einlesen und prüfen --------------------------------------------------------------


def test_format_1_is_read() -> None:
    document = parse_document(_document())

    assert [box.id for box in document.boxes] == ["k01", "k02"]
    kerzen = document.items[2]
    assert (kerzen.parent_id, kerzen.important, kerzen.needs_check) == ("k01-karton", True, True)
    assert document.photo_names() == ["k02-lampe.jpg"]


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ([], "kein Inventar"),
        (_document(schema_version=9), "Unbekanntes Format"),
        (_document(kisten="nix"), "keine Liste"),
        (_objects((0, {"id": "K01 Akkus"})), "ungültige ID"),
        (_objects((0, {"anzahl": 0})), "ab 1"),
        (_objects((0, {"anzahl": True})), "ab 1"),
        (_objects((0, {"wichtig": "ja"})), "ja/nein"),
        (_objects((0, {"name": " "})), "„name“ fehlt"),
        (_objects((0, {"link": "http://unsicher.test"})), "https://"),
        (_objects((0, {"foto": "../../etc/passwd.jpg"})), "fotos/<name>.jpg"),
        (_objects((0, {"kiste": ""})), "genau einer Kiste"),
        (_objects((0, {"in": "fehlt"})), "Behälter „fehlt“ fehlt"),
        (_objects((2, {"kiste": "k02"})), "anderen Ort"),
        (_objects((1, {"in": "k01-kerzen"})), "in sich selbst"),
        (_objects((1, {"id": "k01-akkus"})), "mehrfach"),
    ],
)
def test_invalid_documents_are_rejected(document: object, message: str) -> None:
    with pytest.raises(InventoryFileError, match=message):
        parse_document(document)


def test_all_problems_are_reported_at_once() -> None:
    document = _objects((0, {"anzahl": 0}), (1, {"wichtig": "ja"}))

    with pytest.raises(InventoryFileError) as caught:
        parse_document(document)

    assert len(caught.value.problems) == 2


# --- Einspielen -----------------------------------------------------------------------


def _get_item(session: Session, item_id: str) -> StorageItem:
    item = session.get(StorageItem, item_id)
    assert item is not None
    return item


def _get_box(session: Session, box_id: str) -> StorageBox:
    box = session.get(StorageBox, box_id)
    assert box is not None
    return box


def test_import_creates_everything(session: Session, photo_dir: Path) -> None:
    result = _import(session, photo_dir, _document(), LAMP_PHOTO)

    assert (result.boxes.created, result.items.created) == (2, 4)
    kerzen = _get_item(session, "k01-kerzen")
    assert (kerzen.box_id, kerzen.parent_id, kerzen.quantity) == ("k01", "k01-karton", 10)
    assert _get_item(session, "k02-lampe").photo == "k02-lampe.jpg"
    assert (photo_dir / "k02-lampe.jpg").read_bytes() == JPEG


def test_second_import_changes_nothing(session: Session, photo_dir: Path) -> None:
    _import(session, photo_dir, _document(), LAMP_PHOTO)
    session.commit()

    result = _import(session, photo_dir, _document())

    assert (result.boxes.created, result.boxes.updated, result.boxes.unchanged) == (0, 0, 2)
    assert (result.items.created, result.items.updated, result.items.unchanged) == (0, 0, 4)


def test_import_updates_and_never_deletes(session: Session, photo_dir: Path) -> None:
    _import(session, photo_dir, _document(), LAMP_PHOTO)
    smaller = _objects((0, {"anzahl": 2}))
    smaller["objekte"] = smaller["objekte"][:1]  # nur noch die Akkus

    result = _import(session, photo_dir, smaller)

    assert (result.items.updated, result.items.created) == (1, 0)
    assert _get_item(session, "k01-akkus").quantity == 2
    assert session.get(StorageItem, "k02-lampe") is not None


def test_empty_photo_keeps_existing_photo(session: Session, photo_dir: Path) -> None:
    _import(session, photo_dir, _document(), LAMP_PHOTO)

    _import(session, photo_dir, _objects((3, {"foto": ""})))

    assert _get_item(session, "k02-lampe").photo == "k02-lampe.jpg"


def test_missing_photo_rejects_the_import(session: Session, photo_dir: Path) -> None:
    with pytest.raises(InventoryFileError, match="Foto fehlt: fotos/k02-lampe.jpg"):
        _import(session, photo_dir, _document())

    assert session.get(StorageBox, "k01") is None


def test_photo_already_in_tellerplan_is_enough(session: Session, photo_dir: Path) -> None:
    photo_dir.mkdir()
    (photo_dir / "k02-lampe.jpg").write_bytes(JPEG)

    result = _import(session, photo_dir, _document())

    assert result.items.created == 4


def test_format_1_keeps_shelf_assignment(session: Session, photo_dir: Path) -> None:
    _import(session, photo_dir, _document(), LAMP_PHOTO)
    create_shelf(session, "r01", "R01")
    assign_box(session, "k01", "r01")

    _import(session, photo_dir, _objects((0, {"notiz": "neu"})))

    assert _get_box(session, "k01").shelf_id == "r01"


def test_code_taken_by_another_box_is_rejected(session: Session, photo_dir: Path) -> None:
    _import(session, photo_dir, _document(), LAMP_PHOTO)
    renamed = _document()
    renamed["kisten"][0]["id"] = "k09"
    renamed["objekte"] = []

    with pytest.raises(InventoryFileError, match="gehört in Tellerplan schon zu „k01“"):
        import_document(session, parse_document(renamed))


def test_unknown_shelf_is_rejected(session: Session, photo_dir: Path) -> None:
    document = _document(schema_version=2)
    document["kisten"][0]["regal"] = "r99"

    with pytest.raises(InventoryFileError, match="Regal „r99“ gibt es nicht"):
        _import(session, photo_dir, document, LAMP_PHOTO)


def test_content_only_in_tellerplan_follows_its_container(
    session: Session, photo_dir: Path
) -> None:
    _import(session, photo_dir, _document(), LAMP_PHOTO)
    create_item(session, ItemInput(name="Streichhölzer", parent_id="k01-kerzen"))

    # Der Karton (mit den Kerzen darin) wandert in der Datei in K02
    _import(session, photo_dir, _objects((1, {"kiste": "k02"}), (2, {"kiste": "k02"})))

    assert _get_item(session, "streichhoelzer").box_id == "k02"


# --- Ausgeben -------------------------------------------------------------------------


def test_export_and_reimport_give_the_same_inventory(
    session: Session, photo_dir: Path, tmp_path: Path
) -> None:
    _import(session, photo_dir, _document(), LAMP_PHOTO)
    create_shelf(session, "r01", "R01", "Vorrat")
    assign_box(session, "k01", "r01")
    create_item(session, ItemInput(name="Mehl", place=Place(shelf_id="r01"), quantity=3))
    exported = export_document(session, date(2026, 11, 29))

    assert exported["schema_version"] == 2
    assert "bild_asset_id" not in exported["objekte"][0]
    archive = read_archive(build_archive(exported, photo_dir))
    assert archive.photos == LAMP_PHOTO

    session.rollback()  # leere Datenbank: nichts von oben ist committet
    result = import_archive(session, archive, tmp_path / "andere_fotos")

    assert result.shelves.created == 1
    assert _get_box(session, "k01").shelf_id == "r01"
    assert _get_item(session, "mehl").shelf_id == "r01"
    assert export_document(session, date(2026, 11, 29)) == exported


# --- Archiv ---------------------------------------------------------------------------


def test_archive_rejects_fake_photos() -> None:
    content = _zip(_document(), {"fotos/k02-lampe.jpg": b"kein jpeg", "notiz.txt": b"x"})

    with pytest.raises(InventoryFileError, match="kein JPEG"):
        read_archive(content)


def _zip_in_folder(folder: str, extra: dict[str, bytes] | None = None) -> bytes:
    """Wie ein gepackter Ordner: Jeder Eintrag beginnt mit dem Ordnernamen."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{folder}/", "")
        archive.writestr(f"{folder}/inventar.json", json.dumps(_document()))
        archive.writestr(f"{folder}/fotos/k02-lampe.jpg", JPEG)
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return buffer.getvalue()


def test_archive_of_a_packed_folder_is_read() -> None:
    archive = read_archive(_zip_in_folder("data"))

    assert archive.photos == LAMP_PHOTO
    assert parse_document(archive.document).photo_names() == ["k02-lampe.jpg"]


def test_macos_extras_are_ignored() -> None:
    extras = {"__MACOSX/data/._inventar.json": b"x", "__MACOSX/data/fotos/._k02-lampe.jpg": b"x"}

    assert read_archive(_zip_in_folder("data", extras)).photos == LAMP_PHOTO


def test_photos_outside_the_folder_are_ignored() -> None:
    archive = read_archive(_zip_in_folder("data", {"fotos/fremd.jpg": JPEG}))

    assert archive.photos == LAMP_PHOTO


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ({"inventar.json": b"{}"}, "mehrfach"),
        ({"anders/inventar.json": b"{}"}, "mehrfach"),
    ],
)
def test_ambiguous_archives_are_rejected(extra: dict[str, bytes], message: str) -> None:
    with pytest.raises(InventoryFileError, match=message):
        read_archive(_zip_in_folder("data", extra))


def test_document_nested_too_deep_is_not_found() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a/b/inventar.json", "{}")

    with pytest.raises(InventoryFileError, match="ganz oben oder in einem Ordner"):
        read_archive(buffer.getvalue())


def test_archive_paths_are_never_used_for_writing() -> None:
    content = _zip(_document(), {"../fotos/k02-lampe.jpg": JPEG, "fotos/../../x.jpg": JPEG})

    assert read_archive(content).photos == {}


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"kein zip", "kein gültiges ZIP"),
        (_zip_without_document(), "fehlt „inventar.json“"),
    ],
)
def test_broken_archives(content: bytes, message: str) -> None:
    with pytest.raises(InventoryFileError, match=message):
        read_archive(content)


def test_archive_size_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(archive_module, "MAX_UNPACKED_BYTES", 10)
    with pytest.raises(InventoryFileError, match="größer als"):
        read_archive(_zip(_document(), {}))

    monkeypatch.setattr(archive_module, "MAX_UNPACKED_BYTES", 10**9)
    monkeypatch.setattr(archive_module, "MAX_ENTRIES", 1)
    with pytest.raises(InventoryFileError, match="mehr als 1 Einträge"):
        read_archive(_zip(_document(), {"fotos/a.jpg": JPEG}))


# --- Seite ----------------------------------------------------------------------------


def test_admin_page_imports_zip_and_exports_it_again(ingress_client: TestClient) -> None:
    upload = _zip(_document(), {"fotos/k02-lampe.jpg": JPEG})

    response = ingress_client.post(
        "/settings/inventory", files={"file": ("inventar.zip", upload, "application/zip")}
    )

    assert response.status_code == 200
    assert "4 neu" in response.text
    exported = ingress_client.get("/settings/inventory/export")
    assert exported.headers["content-type"] == "application/zip"
    assert "kellerinventar-" in exported.headers["content-disposition"]
    assert read_archive(exported.content).photos == LAMP_PHOTO


def test_admin_page_shows_all_problems(ingress_client: TestClient) -> None:
    broken = json.dumps(_objects((0, {"anzahl": 0}), (1, {"wichtig": "ja"}))).encode()

    response = ingress_client.post(
        "/settings/inventory", files={"file": ("inventar.json", broken, "application/json")}
    )

    assert "es wurde nichts geändert" in response.text
    assert "„anzahl“ muss eine ganze Zahl ab 1 sein" in response.text
    assert "„wichtig“ ist nicht ja/nein" in response.text
