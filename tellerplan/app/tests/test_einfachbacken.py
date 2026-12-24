"""Abruf bei Einfach Backen (0.8.0 Schritt C2), ohne Netzwerk."""

from __future__ import annotations

from typing import Any

import pytest
from test_chefkoch import FakeSession

import einfachbacken as einfachbacken_module
from einfachbacken import (
    EinfachBackenClient,
    EinfachBackenError,
    EinfachBackenPageNotReadyError,
    EinfachBackenRecipeMissingError,
)


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> type[FakeSession]:
    FakeSession.status, FakeSession.requests = 200, []
    FakeSession.body = "<html>Möhrenkuchen, in mehreren Stücken</html>".encode()
    monkeypatch.setattr(einfachbacken_module, "ClientSession", FakeSession)
    return FakeSession


def test_page_is_read_completely_without_redirects(web: type[FakeSession]) -> None:
    page = EinfachBackenClient().recipe_page("moehrenkuchen")

    assert page == "<html>Möhrenkuchen, in mehreren Stücken</html>"
    [(url, options)] = web.requests
    assert url == "https://www.einfachbacken.de/rezepte/moehrenkuchen"
    assert options["allow_redirects"] is False


@pytest.mark.parametrize("slug", ["", "../user", "a/b", "A", "a?b", "a\n", "-a", "a" * 101])
def test_other_slugs_are_not_requested(web: type[FakeSession], slug: str) -> None:
    with pytest.raises(EinfachBackenRecipeMissingError, match="kein Rezept"):
        EinfachBackenClient().recipe_page(slug)
    assert web.requests == []


@pytest.mark.parametrize(("status", "message"), [(404, "404"), (410, "410"), (301, "neuen Link")])
def test_only_this_recipe_is_missing(web: type[FakeSession], status: int, message: str) -> None:
    web.status = status
    web.body = b"<title>Seite wurde nicht gefunden - 404 | Einfach Backen</title>"

    with pytest.raises(EinfachBackenRecipeMissingError, match=message):
        EinfachBackenClient().recipe_page("kuchen")


def test_404_without_error_page_is_only_temporary(web: type[FakeSession]) -> None:
    # Befund B5: leere Seite mit 404, obwohl es das Rezept gibt
    web.status = 404
    web.body = b"<title>Einfach backen</title>"

    with pytest.raises(EinfachBackenPageNotReadyError, match="gerade nicht"):
        EinfachBackenClient().recipe_page("mooskuchen")


@pytest.mark.parametrize("status", [403, 429, 500])
def test_other_status_means_unreachable(web: type[FakeSession], status: int) -> None:
    web.status = status

    with pytest.raises(EinfachBackenError, match=str(status)) as caught:
        EinfachBackenClient().recipe_page("kuchen")
    assert not isinstance(caught.value, EinfachBackenRecipeMissingError)


def test_unreadable_page_means_missing(web: type[FakeSession]) -> None:
    web.body = b"\xff\xfe"

    with pytest.raises(EinfachBackenRecipeMissingError, match="unlesbar"):
        EinfachBackenClient().recipe_page("kuchen")


def test_size_is_limited(web: type[FakeSession], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(einfachbacken_module, "MAX_PAGE_BYTES", 10)

    with pytest.raises(EinfachBackenRecipeMissingError, match="unerwartet groß"):
        EinfachBackenClient().recipe_page("kuchen")


def test_network_error_means_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    class Broken(FakeSession):
        def get(self, url: str, **kwargs: Any) -> Any:
            raise TimeoutError

    monkeypatch.setattr(einfachbacken_module, "ClientSession", Broken)

    with pytest.raises(EinfachBackenError, match="nicht erreichbar") as caught:
        EinfachBackenClient().recipe_page("kuchen")
    assert not isinstance(caught.value, EinfachBackenRecipeMissingError)
