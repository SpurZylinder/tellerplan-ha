"""Kellerinventar (0.7.0, L4): pflegen am Handy, Fotos, Vorrat, Kisten und Regale, Rechte."""

import io
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from conftest import ADMIN_ID, MEMBER_ID
from db import create_session_factory
from main import create_app
from modules.inventory.models import StorageBox, StorageItem, StorageShelf
from modules.inventory.photos import PhotoError, prepare_photo
from modules.inventory.service import (
    InventoryError,
    ItemInput,
    Place,
    change_quantity,
    create_box,
    create_item,
    create_shelf,
    mark_checked,
    new_place_id,
    update_box,
    update_shelf,
)
from security import INGRESS_PROXY_IP
from settings import Settings
from supervisor import TOKEN_ENV_VAR


def _image(width: int, height: int, kind: str = "JPEG", orientation: int | None = None) -> bytes:
    image = Image.new("RGB" if kind == "JPEG" else "RGBA", (width, height), (200, 30, 30))
    buffer = io.BytesIO()
    if orientation is not None:
        exif = Image.Exif()
        exif[0x0112] = orientation  # Ausrichtung, wie das iPhone sie speichert
        image.save(buffer, kind, exif=exif)
    else:
        image.save(buffer, kind)
    return buffer.getvalue()


def _size(jpeg: bytes) -> tuple[int, int]:
    with Image.open(io.BytesIO(jpeg)) as image:
        assert image.format == "JPEG"
        return image.size


# --- Fotos ----------------------------------------------------------------------------


def test_photo_is_shrunk_to_the_limit() -> None:
    assert _size(prepare_photo(_image(3000, 2000), 1600)) == (1600, 1067)


def test_small_photo_stays_small() -> None:
    assert _size(prepare_photo(_image(800, 600), 1600)) == (800, 600)


def test_photo_is_turned_upright_and_loses_its_metadata() -> None:
    # Orientierung 6: Das iPhone hielt das Bild hochkant, gespeichert ist es quer
    jpeg = prepare_photo(_image(400, 300, orientation=6), 1600)

    assert _size(jpeg) == (300, 400)
    with Image.open(io.BytesIO(jpeg)) as image:
        assert 0x0112 not in image.getexif()


def test_png_with_transparency_becomes_jpeg() -> None:
    assert _size(prepare_photo(_image(100, 50, kind="PNG"), 1600)) == (100, 50)


def test_non_images_are_rejected() -> None:
    with pytest.raises(PhotoError, match="nicht gelesen"):
        prepare_photo(b"kein Bild", 1600)


# --- Fachlogik ------------------------------------------------------------------------


@pytest.fixture
def cellar(session: Session) -> Session:
    create_shelf(session, "r01", "R01", "Vorrat")
    create_box(session, "k01", "K01", "Küche")
    create_box(session, "k02", "K02", "Deko")
    return session


def test_place_ids_come_from_the_code(cellar: Session) -> None:
    assert new_place_id(cellar, StorageBox, "K09") == "k09"
    assert new_place_id(cellar, StorageBox, "K01") == "k01-2"
    with pytest.raises(InventoryError, match="Buchstaben oder Ziffern"):
        new_place_id(cellar, StorageShelf, "!!")


def test_update_box_keeps_its_id_and_checks_the_code(cellar: Session) -> None:
    box = update_box(cellar, "k01", "K01", " Küche & Backen ", "hinten", "r01")

    assert (box.id, box.name, box.location, box.shelf_id) == (
        "k01",
        "Küche & Backen",
        "hinten",
        "r01",
    )
    with pytest.raises(InventoryError, match="schon vergeben"):
        update_box(cellar, "k01", "k02")


def test_update_shelf(cellar: Session) -> None:
    shelf = update_shelf(cellar, "r01", "R1", "Vorratsregal", "links")

    assert (shelf.id, shelf.code, shelf.name) == ("r01", "R1", "Vorratsregal")


def test_quantity_never_drops_below_one(cellar: Session) -> None:
    mehl = create_item(cellar, ItemInput("Mehl", Place(shelf_id="r01"), quantity=2))

    assert change_quantity(cellar, mehl.id, -1).quantity == 1
    with pytest.raises(InventoryError, match="mindestens 1"):
        change_quantity(cellar, mehl.id, -1)
    assert change_quantity(cellar, mehl.id, 1).quantity == 2


def test_mark_checked(cellar: Session) -> None:
    item = create_item(cellar, ItemInput("Lampe", Place(box_id="k01"), needs_check=True))

    assert mark_checked(cellar, item.id).needs_check is False


# --- Seiten ---------------------------------------------------------------------------


@pytest.fixture
def in_addon(monkeypatch: pytest.MonkeyPatch) -> None:
    # Mit Supervisor gelten die Rollen aus Home Assistant (ohne: lokaler Verwalter)
    monkeypatch.setenv(TOKEN_ENV_VAR, "supervisor-token")


def _client(settings: Settings, options_file: Path, user_id: str) -> TestClient:
    return TestClient(
        create_app(settings, options_file),
        base_url=f"http://testserver:{settings.ingress_port}",
        client=(INGRESS_PROXY_IP, 50000),
        headers={"x-remote-user-id": user_id, "x-remote-user-name": "x"},
        follow_redirects=False,
    )


def _seed(client: TestClient) -> None:
    with create_session_factory(client.app.state.engine)() as session:
        create_shelf(session, "r01", "R01", "Vorrat")
        create_box(session, "k01", "K01", "Küche", shelf_id="r01")
        create_box(session, "k02", "K02", "Deko")
        karton = create_item(session, ItemInput("Karton", Place(box_id="k01")), "karton")
        create_item(session, ItemInput("Kerzen", parent_id=karton.id), "kerzen")
        create_item(session, ItemInput("Mehl", Place(shelf_id="r01"), quantity=2), "mehl")
        session.commit()


@pytest.fixture
def admin(in_addon: None, migrated: Settings, options_file: Path) -> Iterator[TestClient]:
    client = _client(migrated, options_file, ADMIN_ID)
    _seed(client)
    yield client
    client.app.state.engine.dispose()


@pytest.fixture
def member(
    in_addon: None, admin: TestClient, migrated: Settings, options_file: Path
) -> Iterator[TestClient]:
    client = _client(migrated, options_file, MEMBER_ID)
    yield client
    client.app.state.engine.dispose()


def _item(client: TestClient, item_id: str) -> StorageItem | None:
    with create_session_factory(client.app.state.engine)() as session:
        item = session.get(StorageItem, item_id)
        if item is not None:
            session.expunge(item)
        return item


def _box(client: TestClient, box_id: str) -> StorageBox | None:
    with create_session_factory(client.app.state.engine)() as session:
        box = session.get(StorageBox, box_id)
        if box is not None:
            session.expunge(box)
        return box


ITEM = {
    "name": "Kühlakkus",
    "anzahl": "4",
    "ort": "kiste:k02",
    "in": "",
    "link": "",
    "notiz": "blau",
}


def test_new_item_form_preselects_the_place(member: TestClient) -> None:
    page = member.get("/keller/neu", params={"ort": "kiste:k01", "zurueck": "kiste:k01"}).text

    assert '<option value="kiste:k01" selected>K01 Küche</option>' in page
    assert '<option value="karton">Karton</option>' in page  # Behälter in K01
    assert '<option value="regal:r01">R01 Vorrat</option>' in page


def test_new_item_in_a_subbox_takes_its_place(member: TestClient) -> None:
    page = member.get("/keller/neu", params={"in": "kerzen"}).text

    assert '<option value="kiste:k01" selected>' in page
    assert '<option value="kerzen" selected>' in page


def test_member_creates_an_item(member: TestClient) -> None:
    response = member.post("/keller/neu", data=ITEM)

    assert response.status_code == 303
    assert response.headers["location"] == "/keller/kiste/k02"
    akkus = _item(member, "kuehlakkus")
    assert akkus is not None and (akkus.box_id, akkus.quantity, akkus.note) == ("k02", 4, "blau")


def test_create_into_a_subbox(member: TestClient) -> None:
    member.post("/keller/neu", data={**ITEM, "ort": "kiste:k02", "in": "karton"})

    akkus = _item(member, "kuehlakkus")
    assert akkus is not None and (akkus.box_id, akkus.parent_id) == ("k01", "karton")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"ort": ""}, "Kiste oder Regal fehlt"),
        ({"anzahl": "viele"}, "ganze Zahl"),
        ({"anzahl": "0"}, "mindestens 1"),
        ({"link": "http://unsicher.test"}, "https://"),
    ],
)
def test_errors_keep_the_input(member: TestClient, changes: dict[str, str], message: str) -> None:
    response = member.post("/keller/neu", data={**ITEM, **changes})

    assert response.status_code == 200
    assert message in response.text
    assert 'value="Kühlakkus"' in response.text
    assert _item(member, "kuehlakkus") is None


def test_photo_upload_is_shrunk_and_shown(member: TestClient, migrated: Settings) -> None:
    files = {"foto": ("IMG_0001.jpg", _image(3000, 2000), "image/jpeg")}

    member.post("/keller/neu", data=ITEM, files=files)

    akkus = _item(member, "kuehlakkus")
    assert akkus is not None and akkus.photo == "kuehlakkus.jpg"
    assert _size((migrated.inventory_photo_dir / "kuehlakkus.jpg").read_bytes()) == (1600, 1067)
    assert 'src="/keller/fotos/kuehlakkus.jpg?v=' in member.get("/keller/kiste/k02").text


def test_bad_photo_creates_nothing(member: TestClient) -> None:
    files = {"foto": ("notiz.txt", b"kein Bild", "text/plain")}

    response = member.post("/keller/neu", data=ITEM, files=files)

    assert "nicht gelesen" in response.text
    assert _item(member, "kuehlakkus") is None


def test_photo_can_be_replaced_and_removed(member: TestClient, migrated: Settings) -> None:
    files = {"foto": ("a.jpg", _image(500, 500), "image/jpeg")}
    member.post(
        "/keller/objekt/karton", data={**ITEM, "name": "Karton", "ort": "kiste:k01"}, files=files
    )
    photo = migrated.inventory_photo_dir / "karton.jpg"
    assert photo.is_file()

    member.post(
        "/keller/objekt/karton",
        data={**ITEM, "name": "Karton", "ort": "kiste:k01", "foto_entfernen": "true"},
    )

    assert _item(member, "karton").photo == ""  # type: ignore[union-attr]
    assert not photo.exists()


def test_edit_moves_an_item_with_its_content(member: TestClient) -> None:
    page = member.get("/keller/objekt/karton", params={"zurueck": "kiste:k01"}).text
    assert 'value="Karton"' in page and "Darin" in page and "Kerzen" in page

    response = member.post(
        "/keller/objekt/karton",
        data={"name": "Karton", "anzahl": "1", "ort": "kiste:k02", "zurueck": "kiste:k01"},
    )

    assert response.headers["location"] == "/keller/kiste/k01"
    assert _item(member, "kerzen").box_id == "k02"  # type: ignore[union-attr]


def test_container_choices_leave_out_the_item_and_its_content(member: TestClient) -> None:
    options = member.get("/keller/behaelter", params={"ort": "kiste:k01", "objekt": "karton"}).text

    assert "Karton" not in options and "Kerzen" not in options
    assert "direkt in Kiste" in options
    # Angeboten werden nur Unterboxen (in Kerzen liegt nichts), eingerückt nach Tiefe
    with create_session_factory(member.app.state.engine)() as session:
        create_item(session, ItemInput("Docht", parent_id="kerzen"), "docht")
        session.commit()
    nested = member.get("/keller/behaelter", params={"ort": "kiste:k01"}).text
    assert '<option value="karton">Karton</option>' in nested
    assert '<option value="kerzen"> Kerzen</option>' in nested
    assert "Docht" not in nested


def test_stock_plus_and_minus(member: TestClient) -> None:
    form = {"zurueck": "regal:r01"}
    response = member.post("/keller/objekt/mehl/anzahl", data={**form, "delta": "1"})
    assert response.headers["location"] == "/keller/regal/r01"
    assert _item(member, "mehl").quantity == 3  # type: ignore[union-attr]

    for _ in range(4):
        member.post("/keller/objekt/mehl/anzahl", data={**form, "delta": "-1"})
    assert _item(member, "mehl").quantity == 1  # type: ignore[union-attr]
    assert member.post("/keller/objekt/mehl/anzahl", data={"delta": "5"}).status_code == 400


def test_shelf_page_offers_stock_buttons(member: TestClient) -> None:
    page = member.get("/keller/regal/r01").text

    assert 'aria-label="Eine Packung mehr"' in page


def test_checked_removes_the_mark(member: TestClient) -> None:
    with create_session_factory(member.app.state.engine)() as session:
        create_item(session, ItemInput("Lampe", Place(box_id="k02"), needs_check=True), "lampe")
        session.commit()
    assert "✓ geprüft" in member.get("/keller/results", params={"check": "true"}).text

    response = member.post("/keller/objekt/lampe/geprueft", data={"zurueck": "pruefen"})

    assert response.headers["location"] == "/keller?check=true"
    assert _item(member, "lampe").needs_check is False  # type: ignore[union-attr]


def test_admin_deletes_an_item_and_its_photo(admin: TestClient, migrated: Settings) -> None:
    files = {"foto": ("a.jpg", _image(100, 100), "image/jpeg")}
    admin.post(
        "/keller/objekt/kerzen", data={**ITEM, "name": "Kerzen", "in": "karton"}, files=files
    )

    response = admin.post("/keller/objekt/kerzen/loeschen", data={"zurueck": "kiste:k01"})

    assert response.headers["location"] == "/keller/kiste/k01"
    assert _item(admin, "kerzen") is None
    assert not (migrated.inventory_photo_dir / "kerzen.jpg").exists()


def test_container_with_content_is_not_deleted(admin: TestClient) -> None:
    response = admin.post("/keller/objekt/karton/loeschen")

    assert "Erst leeren" in response.text
    assert _item(admin, "karton") is not None


def test_member_may_not_delete(member: TestClient) -> None:
    assert member.post("/keller/objekt/kerzen/loeschen").status_code == 403
    assert "Gegenstand löschen" not in member.get("/keller/objekt/kerzen").text


def test_admin_creates_a_box_on_a_shelf(admin: TestClient) -> None:
    assert "+ Kiste" in admin.get("/keller").text

    response = admin.post(
        "/keller/neue-kiste", data={"code": "K09", "name": "Werkzeug", "regal": "r01"}
    )

    assert response.headers["location"] == "/keller/kiste/k09"
    box = _box(admin, "k09")
    assert box is not None and (box.code, box.shelf_id) == ("K09", "r01")
    duplicate = admin.post("/keller/neue-kiste", data={"code": "k09"})
    assert "schon vergeben" in duplicate.text


def test_member_edits_a_box_but_not_its_code(member: TestClient) -> None:
    page = member.get("/keller/kiste/k02/bearbeiten").text
    assert 'name="code" value="K02" required maxlength="20" readonly' in page

    member.post(
        "/keller/kiste/k02/bearbeiten", data={"code": "X1", "name": "Deko alt", "regal": "r01"}
    )

    box = _box(member, "k02")
    assert box is not None and (box.code, box.name, box.shelf_id) == ("K02", "Deko alt", "r01")


def test_box_and_shelf_are_only_deleted_when_empty(admin: TestClient) -> None:
    assert "liegt noch etwas" in admin.post("/keller/kiste/k01/loeschen").text
    assert admin.post("/keller/kiste/k02/loeschen").headers["location"] == "/keller"
    assert _box(admin, "k02") is None
    assert "stehen noch Kisten" in admin.post("/keller/regal/r01/loeschen").text


def test_admin_creates_and_edits_a_shelf(admin: TestClient) -> None:
    response = admin.post(
        "/keller/neues-regal", data={"code": "R02", "name": "Garage", "ort": "links"}
    )
    assert response.headers["location"] == "/keller/regal/r02"

    admin.post("/keller/regal/r02/bearbeiten", data={"code": "R2", "name": "Garage"})

    assert 'Regal <span class="box-code">R2</span> Garage' in admin.get("/keller/regal/r02").text


def test_members_see_no_admin_buttons(member: TestClient) -> None:
    overview = member.get("/keller").text
    assert "+ Neu" in overview and "+ Kiste" not in overview and "+ Regal" not in overview
    shelf = member.get("/keller/regal/r01").text
    assert "+ Gegenstand" in shelf and "Bearbeiten" not in shelf


def test_unknown_item_is_404(member: TestClient) -> None:
    assert member.get("/keller/objekt/fehlt").status_code == 404
    assert member.post("/keller/objekt/fehlt/anzahl", data={"delta": "1"}).status_code == 404
