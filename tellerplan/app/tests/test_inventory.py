"""Kellerinventar (0.7.0, L1): Regale, Kisten, Gegenstände und ihre Regeln."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import clock
from modules.inventory.models import StorageBox, StorageItem
from modules.inventory.service import (
    InventoryError,
    ItemInput,
    Place,
    assign_box,
    contents,
    create_box,
    create_item,
    create_shelf,
    delete_box,
    delete_item,
    delete_shelf,
    descendants,
    new_item_id,
    slug,
    update_item,
)

IN_K01 = Place(box_id="k01")
IN_K02 = Place(box_id="k02")
ON_R01 = Place(shelf_id="r01")


@pytest.fixture
def cellar(session: Session) -> Session:
    """Ein Regal, zwei Kisten (eine davon im Regal)."""
    create_shelf(session, "r01", "R01", "Vorratsregal")
    create_box(session, "k01", "K01", "Küche & Backen", shelf_id="r01")
    create_box(session, "k02", "K02", "Deko")
    return session


def _item(session: Session, name: str, **fields: object) -> StorageItem:
    return create_item(session, ItemInput(name=name, **fields))  # type: ignore[arg-type]


# --- Regale und Kisten ----------------------------------------------------------------


def test_shelf_has_several_boxes(cellar: Session) -> None:
    assign_box(cellar, "k02", "r01")

    boxes = cellar.query(StorageBox).filter_by(shelf_id="r01").all()
    assert {box.id for box in boxes} == {"k01", "k02"}


def test_box_can_leave_its_shelf(cellar: Session) -> None:
    assign_box(cellar, "k01", None)

    assert cellar.get(StorageBox, "k01").shelf_id is None  # type: ignore[union-attr]


def test_box_content_follows_the_box_to_another_shelf(cellar: Session) -> None:
    create_shelf(cellar, "r02", "R02")
    akkus = _item(cellar, "Kühlakkus", place=IN_K01)

    assign_box(cellar, "k01", "r02")

    # Der Gegenstand hängt an der Kiste, nicht am Regal
    assert akkus.box_id == "k01"
    assert cellar.get(StorageBox, "k01").shelf_id == "r02"  # type: ignore[union-attr]


def test_ids_are_checked(session: Session) -> None:
    with pytest.raises(InventoryError, match="Ungültige ID"):
        create_box(session, "K 01", "K01")


def test_duplicate_id_and_code_are_rejected(cellar: Session) -> None:
    with pytest.raises(InventoryError, match="gibt es schon"):
        create_box(cellar, "k01", "K99")
    with pytest.raises(InventoryError, match="schon vergeben"):
        create_box(cellar, "k03", "k01")  # Kürzel ohne Groß/klein


def test_unknown_shelf_is_rejected(cellar: Session) -> None:
    with pytest.raises(InventoryError, match="gibt es nicht"):
        assign_box(cellar, "k01", "r99")


def test_box_can_only_be_deleted_when_empty(cellar: Session) -> None:
    akkus = _item(cellar, "Kühlakkus", place=IN_K02)

    with pytest.raises(InventoryError, match="liegt noch etwas"):
        delete_box(cellar, "k02")

    delete_item(cellar, akkus.id)
    delete_box(cellar, "k02")
    assert cellar.get(StorageBox, "k02") is None


def test_shelf_can_only_be_deleted_without_boxes_and_items(cellar: Session) -> None:
    with pytest.raises(InventoryError, match="stehen noch Kisten"):
        delete_shelf(cellar, "r01")

    assign_box(cellar, "k01", None)
    mehl = _item(cellar, "Mehl", place=ON_R01)
    with pytest.raises(InventoryError, match="steht noch etwas"):
        delete_shelf(cellar, "r01")

    delete_item(cellar, mehl.id)
    delete_shelf(cellar, "r01")


# --- Gegenstände ----------------------------------------------------------------------


def test_item_directly_on_shelf_counts_packages(cellar: Session) -> None:
    mehl = _item(cellar, "Mehl Type 405", place=ON_R01, quantity=3)

    assert (mehl.shelf_id, mehl.box_id, mehl.quantity) == ("r01", None, 3)


def test_item_needs_exactly_one_place(cellar: Session) -> None:
    with pytest.raises(InventoryError, match="genau einer"):
        Place(box_id="k01", shelf_id="r01")
    with pytest.raises(InventoryError, match="genau einer"):
        Place()
    with pytest.raises(InventoryError, match="fehlt"):
        _item(cellar, "Irgendwo")


def test_database_also_enforces_one_place(cellar: Session) -> None:
    cellar.add(
        StorageItem(
            id="nirgends",
            name="Nirgends",
            quantity=1,
            link="",
            note="",
            photo="",
            created_at=clock.now(),
            updated_at=clock.now(),
        )
    )
    with pytest.raises(IntegrityError):
        cellar.flush()


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"name": "  "}, "Name fehlt"),
        ({"name": "Akkus", "quantity": 0}, "mindestens 1"),
        ({"name": "Akkus", "link": "http://ikea.de"}, "https://"),
    ],
)
def test_item_fields_are_checked(cellar: Session, fields: dict[str, object], message: str) -> None:
    with pytest.raises(InventoryError, match=message):
        _item(cellar, place=IN_K01, **fields)


def test_unknown_box_is_rejected(cellar: Session) -> None:
    with pytest.raises(InventoryError, match="gibt es nicht"):
        _item(cellar, "Akkus", place=Place(box_id="k99"))


def test_item_in_subbox_takes_its_place(cellar: Session) -> None:
    karton = _item(cellar, "Karton Geburtstag", place=IN_K01)
    kerzen = _item(cellar, "Kerzen", parent_id=karton.id)

    assert (kerzen.box_id, kerzen.parent_id) == ("k01", karton.id)
    assert contents(cellar, karton.id) == [kerzen]


def test_subbox_must_be_in_the_same_place(cellar: Session) -> None:
    karton = _item(cellar, "Karton", place=IN_K01)

    with pytest.raises(InventoryError, match="anderen Ort"):
        _item(cellar, "Kerzen", place=IN_K02, parent_id=karton.id)


def test_item_cannot_be_inside_itself_or_its_descendants(cellar: Session) -> None:
    aussen = _item(cellar, "Außen", place=IN_K01)
    innen = _item(cellar, "Innen", parent_id=aussen.id)

    with pytest.raises(InventoryError, match="in sich selbst"):
        update_item(cellar, aussen.id, ItemInput(name="Außen", parent_id=aussen.id))
    with pytest.raises(InventoryError, match="in sich selbst"):
        update_item(cellar, aussen.id, ItemInput(name="Außen", parent_id=innen.id))


def test_moving_a_subbox_moves_its_whole_content(cellar: Session) -> None:
    karton = _item(cellar, "Karton", place=IN_K01)
    tuete = _item(cellar, "Tüte", parent_id=karton.id)
    kerzen = _item(cellar, "Kerzen", parent_id=tuete.id)

    update_item(cellar, karton.id, ItemInput(name="Karton", place=ON_R01))

    assert {(item.box_id, item.shelf_id) for item in (karton, tuete, kerzen)} == {(None, "r01")}
    assert descendants(cellar, karton.id) == [tuete, kerzen]


def test_taking_an_item_out_of_a_subbox(cellar: Session) -> None:
    karton = _item(cellar, "Karton", place=IN_K01)
    kerzen = _item(cellar, "Kerzen", parent_id=karton.id)

    update_item(cellar, kerzen.id, ItemInput(name="Kerzen", place=IN_K02))

    assert (kerzen.box_id, kerzen.parent_id) == ("k02", None)
    assert contents(cellar, karton.id) == []


def test_subbox_can_only_be_deleted_when_empty(cellar: Session) -> None:
    karton = _item(cellar, "Karton", place=IN_K01)
    _item(cellar, "Kerzen", parent_id=karton.id)

    with pytest.raises(InventoryError, match="Erst leeren"):
        delete_item(cellar, karton.id)


def test_update_keeps_created_and_sets_updated(
    cellar: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    akkus = _item(cellar, "Akkus", place=IN_K01)
    created = akkus.created_at
    later = created.replace(year=created.year + 1)
    monkeypatch.setattr(clock, "now", lambda: later)

    update_item(cellar, akkus.id, ItemInput(name="Kühlakkus", place=IN_K01, important=True))

    assert (akkus.name, akkus.important) == ("Kühlakkus", True)
    assert (akkus.created_at, akkus.updated_at) == (created, later)


# --- IDs ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Kühlakkus", "kuehlakkus"),
        ("Oster- & Weihnachtsdeko", "oster-weihnachtsdeko"),
        ("Crème brûlée Förmchen", "creme-brulee-foermchen"),
        ("Maß", "mass"),
        ("!!!", ""),
    ],
)
def test_slug(name: str, expected: str) -> None:
    assert slug(name) == expected


def test_new_ids_count_up_on_collision(cellar: Session) -> None:
    first = _item(cellar, "Kühlakkus", place=IN_K01)
    second = _item(cellar, "Kühlakkus", place=IN_K02)

    assert (first.id, second.id) == ("kuehlakkus", "kuehlakkus-2")
    assert new_item_id(cellar, "!!!") == "gegenstand"


def test_existing_id_is_kept_for_import(cellar: Session) -> None:
    item = create_item(cellar, ItemInput(name="Kühlakkus", place=IN_K01), "k01-kuehlakkus")

    assert item.id == "k01-kuehlakkus"
    with pytest.raises(InventoryError, match="gibt es schon"):
        create_item(cellar, ItemInput(name="Doppelt", place=IN_K01), "k01-kuehlakkus")
