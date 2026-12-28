"""Kellerinventar (0.7.0, L3): Übersicht, Suche ohne Akzente, Weg, Filter, Seiten, Fotos."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from db import create_session_factory
from modules.inventory.models import StorageItem
from modules.inventory.service import (
    ItemInput,
    Place,
    create_box,
    create_item,
    create_shelf,
)
from modules.inventory.views import find, load_inventory, match_span, normalize, overview
from web.templating import highlight

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 32


def _fill(session: Session) -> None:
    """Erfundener Keller: ein Regal mit einer Kiste und Vorrat, eine Kiste ohne Regal."""
    create_shelf(session, "r01", "R01", "Vorratsregal", "links")
    create_box(session, "k01", "K01", "Küche & Backen", shelf_id="r01")
    create_box(session, "k04", "K04", "Geschenke", "hinten")
    create_item(session, ItemInput("Kühlakkus", Place(box_id="k01"), quantity=4), "k01-akkus")
    karton = create_item(session, ItemInput("Karton Geburtstag", Place(box_id="k04")))
    tuete = create_item(session, ItemInput("Tüte", parent_id=karton.id))
    create_item(session, ItemInput("Kerzen", parent_id=tuete.id, note="Zahlenkerzen 3 und 4"))
    create_item(
        session,
        ItemInput("Geschenkband", Place(box_id="k04"), important=True, needs_check=True),
    )
    create_item(session, ItemInput("Mehl Type 405", Place(shelf_id="r01"), quantity=3))


@pytest.fixture
def cellar(session: Session) -> Session:
    _fill(session)
    session.flush()
    return session


def _names(session: Session, query: str = "", **filters: object) -> list[str]:
    hits = find(load_inventory(session), query, **filters)  # type: ignore[arg-type]
    return [hit.node.item.name for hit in hits]


# --- Vergleich ohne Akzente -----------------------------------------------------------


@pytest.mark.parametrize("query", ["kuhl", "Kühl", "KUEHL", "kühlakkus"])
def test_search_ignores_case_accents_and_transliteration(cellar: Session, query: str) -> None:
    assert _names(cellar, query) == ["Kühlakkus"]


def test_normalize() -> None:
    assert normalize("Crème Brûlée") == "creme brulee"
    assert normalize("Maß") == "mass"


@pytest.mark.parametrize(
    ("text", "query", "span"),
    [
        ("Kühlakkus", "kuhl", (0, 4)),
        ("Kühlakkus", "kuehl", (0, 4)),  # „ue“ trifft das eine Zeichen „ü“
        ("Große Kiste", "grosse", (0, 5)),
        ("Kühlakkus", "akku", (4, 8)),
        ("Kühlakkus", "", None),
        ("Kühlakkus", "dose", None),
    ],
)
def test_match_span_points_into_the_original(
    text: str, query: str, span: tuple[int, int] | None
) -> None:
    assert match_span(text, query) == span


def test_highlight_marks_and_escapes() -> None:
    assert str(highlight("<b>Kühlakkus</b>", "kuhl")) == "&lt;b&gt;<mark>Kühl</mark>akkus&lt;/b&gt;"
    assert str(highlight("Dose", "kuhl")) == "Dose"
    assert str(highlight(None, "kuhl")) == ""


# --- Suche und Filter -----------------------------------------------------------------


def test_search_finds_notes(cellar: Session) -> None:
    assert _names(cellar, "zahlenkerzen") == ["Kerzen"]


def test_search_on_box_name_shows_its_top_level_items(cellar: Session) -> None:
    # Die Kiste trifft: ihr Inhalt zählt, Verschachteltes erscheint unter dem Karton
    assert _names(cellar, "geschenke") == ["Geschenkband", "Karton Geburtstag"]


def test_search_on_location_and_shelf(cellar: Session) -> None:
    assert _names(cellar, "hinten") == ["Geschenkband", "Karton Geburtstag"]
    assert _names(cellar, "vorratsregal") == ["Kühlakkus", "Mehl Type 405"]


def test_hit_on_subbox_brings_its_content(cellar: Session) -> None:
    hits = find(load_inventory(cellar), "tüte")

    assert [hit.node.item.name for hit in hits] == ["Tüte"]
    assert [child.item.name for child in hits[0].node.children] == ["Kerzen"]


def test_hit_in_subbox_shows_the_way(cellar: Session) -> None:
    (hit,) = find(load_inventory(cellar), "kerzen")

    assert hit.path == ["K04 Geschenke", "Karton Geburtstag", "Tüte", "Kerzen"]
    assert hit.box is not None and hit.box.id == "k04"


def test_way_includes_the_shelf(cellar: Session) -> None:
    (akkus,) = find(load_inventory(cellar), "akkus")
    (mehl,) = find(load_inventory(cellar), "mehl")

    assert akkus.path == ["R01 Vorratsregal", "K01 Küche & Backen", "Kühlakkus"]
    assert mehl.path == ["R01 Vorratsregal", "Mehl Type 405"]


def test_filters(cellar: Session) -> None:
    assert _names(cellar, needs_check=True) == ["Geschenkband"]
    assert _names(cellar, box_id="k01") == ["Kühlakkus"]
    assert _names(cellar, "kerzen", box_id="k01") == []


def test_overview_groups_by_shelf(cellar: Session) -> None:
    groups = overview(load_inventory(cellar))

    assert [group.shelf.code if group.shelf else None for group in groups] == ["R01", None]
    shelf, loose = groups
    assert [summary.box.code for summary in shelf.boxes] == ["K01"]
    assert [node.item.name for node in shelf.items] == ["Mehl Type 405"]
    k04 = loose.boxes[0]
    assert (k04.item_count, k04.quantity) == (4, 4)
    assert [node.item.name for node in k04.tree] == ["Geschenkband", "Karton Geburtstag"]


# --- Seiten ---------------------------------------------------------------------------


@pytest.fixture
def client(ingress_client: TestClient) -> TestClient:
    with create_session_factory(ingress_client.app.state.engine)() as session:
        _fill(session)
        session.commit()
    return ingress_client


def test_keller_is_the_fourth_tab(client: TestClient) -> None:
    page = client.get("/").text

    assert page.index(">Rezepte<") < page.index(">Keller<")


def test_overview_page(client: TestClient) -> None:
    page = client.get("/keller").text

    assert 'Regal <span class="box-code">R01</span>' in page
    assert "Ohne Regal" in page
    assert "Kühlakkus" in page and "4×" in page
    assert "? Zu prüfen · 1" in page
    assert 'class="item-row important"' in page


def test_boxes_are_collapsed_in_the_overview(client: TestClient) -> None:
    # Wunsch vom Pi-Test 0.6.2: bei „Alle“ eingeklappt, eine gewählte Kiste aufgeklappt
    overview_page = client.get("/keller").text
    assert '<details class="card box-card" id="k04" data-box-card>' in overview_page

    one_box = client.get("/keller", params={"box": "k04"}).text
    assert '<details class="card box-card" id="k04" data-box-card open>' in one_box


def test_shelf_items_are_collapsed_in_the_overview(client: TestClient) -> None:
    # Befund B24: viele Flaschen direkt im Regal drängten die Kisten nach unten
    overview_page = client.get("/keller").text
    assert '<details class="card box-card" id="regal-r01" data-box-card>' in overview_page
    assert "<h3>Direkt im Regal</h3>" in overview_page
    assert '<span class="meta">1 Objekt · 3 Stück</span>' in overview_page

    # Die Regalansicht zeigt die Liste offen
    shelf_page = client.get("/keller/regal/r01").text
    assert 'id="regal-r01"' not in shelf_page and "Mehl Type 405" in shelf_page


def test_photo_opens_in_an_overlay(client: TestClient) -> None:
    # Befund vom Pi-Test 0.6.2: ein Foto als eigene Seite ließ sich in der App nicht schließen
    with create_session_factory(client.app.state.engine)() as session:
        item = session.get(StorageItem, "k01-akkus")
        assert item is not None
        item.photo = "k01-akkus.jpg"
        session.commit()

    for path in ("/keller", "/keller/kiste/k01", "/keller/regal/r01"):
        page = client.get(path).text
        assert "data-photo-dialog" in page and "keller.js" in page
    page = client.get("/keller/kiste/k01").text
    assert re.search(
        r'<a href="/keller/fotos/k01-akkus\.jpg\?v=\d{14}" data-photo="Kühlakkus">', page
    )
    assert 'target="_blank" rel="noopener">\n        <img' not in page


def test_search_fragment_highlights(client: TestClient) -> None:
    fragment = client.get("/keller/results", params={"q": "kuhl"}).text

    assert "<mark>Kühl</mark>akkus" in fragment
    assert "1 Treffer" in fragment
    assert "<html" not in fragment


def test_search_without_javascript(client: TestClient) -> None:
    page = client.get("/keller", params={"q": "kerzen"}).text

    assert "Karton Geburtstag › Tüte" in page


def test_box_filter_and_check_filter(client: TestClient) -> None:
    # Nur der Ergebnisteil zählt; der Platzhalter im Suchfeld nennt selbst „Kühlakkus“
    in_k04 = client.get("/keller/results", params={"box": "k04"}).text
    assert "Geschenkband" in in_k04 and "Kühlakkus" not in in_k04
    checked = client.get("/keller/results", params={"check": "true"}).text
    assert "Geschenkband" in checked and "Kühlakkus" not in checked
    page = client.get("/keller", params={"box": "k04"}).text
    assert '<input type="hidden" name="box" value="k04">' in page
    assert 'href="/keller?box=k04" aria-current="true"' in page


def test_box_page(client: TestClient) -> None:
    page = client.get("/keller/kiste/k04").text

    assert "Geschenke" in page
    assert "4 Objekte · 4 Stück · hinten" in page
    assert "Zahlenkerzen" in page


def test_box_page_shows_its_shelf(client: TestClient) -> None:
    assert "im Regal" in client.get("/keller/kiste/k01").text


def test_unknown_box_and_shelf(client: TestClient) -> None:
    assert client.get("/keller/kiste/k99").status_code == 404
    assert client.get("/keller/regal/r99").status_code == 404


def test_shelf_page(client: TestClient) -> None:
    page = client.get("/keller/regal/r01").text

    assert "Direkt im Regal" in page and "Mehl Type 405" in page
    assert '<span class="qty" aria-label="3 Packungen">3</span>' in page  # Vorrat mit +/−
    assert "Küche &amp; Backen" in page


def test_old_label_hash_is_forwarded(client: TestClient) -> None:
    page = client.get("/keller").text

    assert "keller.js" in page
    assert 'data-box-url="/keller/kiste/__box__"' in page


def test_empty_cellar(ingress_client: TestClient) -> None:
    assert "Noch nichts im Keller" in ingress_client.get("/keller").text


# --- Fotos ----------------------------------------------------------------------------


def test_photo_is_served(client: TestClient) -> None:
    photo_dir: Path = client.app.state.settings.inventory_photo_dir
    photo_dir.mkdir()
    (photo_dir / "k01-akkus.jpg").write_bytes(JPEG)

    response = client.get("/keller/fotos/k01-akkus.jpg")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"


def test_item_with_photo_shows_a_thumbnail(client: TestClient) -> None:
    # Fehler aus dem Probelauf mit echten Daten: der Link zum Foto brach die ganze Seite
    with create_session_factory(client.app.state.engine)() as session:
        item = session.get(StorageItem, "k01-akkus")
        assert item is not None
        item.photo = "k01-akkus.jpg"
        session.commit()

    for path in ("/keller", "/keller/kiste/k01", "/keller/results?q=akkus"):
        page = client.get(path)
        assert page.status_code == 200
        assert 'src="/keller/fotos/k01-akkus.jpg?v=' in page.text


@pytest.mark.parametrize("name", ["fehlt.jpg", "..%2Fapp.db", "app.db", "K01.jpg"])
def test_photo_route_only_serves_photos(client: TestClient, name: str) -> None:
    assert client.get(f"/keller/fotos/{name}").status_code == 404
