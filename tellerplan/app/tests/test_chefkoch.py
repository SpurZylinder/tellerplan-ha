"""Abruf bei der Chefkoch-API (0.8.0 Schritt C1), ohne Netzwerk."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

import chefkoch as chefkoch_module
from chefkoch import ChefkochClient, ChefkochError, ChefkochRecipeMissingError

ID = "1234567890123456"
# Klein, damit jede Antwort in mehreren Stücken ankommt (Befund B4)
CHUNK_BYTES = 7


class FakeResponse:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self.content = SimpleNamespace(read=self._read)
        self._body = body

    async def _read(self, limit: int) -> bytes:
        """Wie aiohttp: nur das nächste Stück, höchstens `limit` Bytes."""
        size = min(limit, CHUNK_BYTES)
        chunk, self._body = self._body[:size], self._body[size:]
        return chunk

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


class FakeSession:
    """`aiohttp.ClientSession` ohne Netzwerk; merkt sich die Anfragen."""

    status = 200
    body = b"{}"
    requests: list[tuple[str, dict[str, Any]]] = []

    def __init__(self, **kwargs: Any) -> None:
        pass

    async def __aenter__(self) -> FakeSession:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        FakeSession.requests.append((url, kwargs))
        return FakeResponse(self.status, self.body)


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> type[FakeSession]:
    FakeSession.status, FakeSession.requests = 200, []
    FakeSession.body = json.dumps({"id": ID, "title": "Linsen-Dal"}).encode()
    monkeypatch.setattr(chefkoch_module, "ClientSession", FakeSession)
    return FakeSession


def test_recipe_is_fetched_by_id_without_redirects(web: type[FakeSession]) -> None:
    assert ChefkochClient().recipe(ID) == {"id": ID, "title": "Linsen-Dal"}

    [(url, options)] = web.requests
    assert url == f"https://api.chefkoch.de/v2/recipes/{ID}"
    assert options["allow_redirects"] is False


@pytest.mark.parametrize("recipe_id", ["", "abc", "12/../x", "https://evil", "1" * 21])
def test_other_ids_are_not_requested(web: type[FakeSession], recipe_id: str) -> None:
    with pytest.raises(ChefkochRecipeMissingError, match="keine Chefkoch-Rezept-ID"):
        ChefkochClient().recipe(recipe_id)
    assert web.requests == []


def test_404_means_only_this_recipe_is_missing(web: type[FakeSession]) -> None:
    web.status = 404

    with pytest.raises(ChefkochRecipeMissingError, match="404"):
        ChefkochClient().recipe(ID)


@pytest.mark.parametrize("status", [301, 429, 500])
def test_other_status_means_unreachable(web: type[FakeSession], status: int) -> None:
    web.status = status

    with pytest.raises(ChefkochError, match=str(status)) as caught:
        ChefkochClient().recipe(ID)
    assert not isinstance(caught.value, ChefkochRecipeMissingError)


@pytest.mark.parametrize("body", [b"<html>", b"[1, 2]", b"\xff\xfe"])
def test_unreadable_answer_means_missing(web: type[FakeSession], body: bytes) -> None:
    web.body = body

    with pytest.raises(ChefkochRecipeMissingError, match="unlesbare"):
        ChefkochClient().recipe(ID)


def test_size_is_limited(web: type[FakeSession], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chefkoch_module, "MAX_RESPONSE_BYTES", 10)
    web.body = b'{"id": "' + b"1" * 20 + b'"}'

    with pytest.raises(ChefkochRecipeMissingError, match="unerwartet groß"):
        ChefkochClient().recipe(ID)


def test_network_error_means_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    class Broken(FakeSession):
        def get(self, url: str, **kwargs: Any) -> FakeResponse:
            raise TimeoutError

    monkeypatch.setattr(chefkoch_module, "ClientSession", Broken)

    with pytest.raises(ChefkochError, match="nicht erreichbar") as caught:
        ChefkochClient().recipe(ID)
    assert not isinstance(caught.value, ChefkochRecipeMissingError)
