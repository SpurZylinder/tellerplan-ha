"""Schreibende Anfragen nur von der eigenen Seite (Befund C-H, Schutz vor CSRF)."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from main import create_app
from settings import Settings
from supervisor import TOKEN_ENV_VAR

# Eine harmlose schreibende Anfrage: ohne Supervisor leitet sie nur auf die Einkaufsliste
WRITE_PATH = "/plan/shopping"
# So schickt Home Assistant jede Anfrage über Ingress (Befund B15): eigener Pfad im Kopf,
# dazu der Host, den der Browser aufgerufen hat
INGRESS = {
    "x-ingress-path": "/api/hassio_ingress/abc",
    "x-forwarded-host": "homeassistant.local:8123",
}


@pytest.fixture
def neighbour_client(migrated: Settings) -> Iterator[TestClient]:
    """Ingress-Port, aber nicht vom Ingress-Proxy (lokal ohne Supervisor erlaubt)."""
    with TestClient(
        create_app(migrated),
        base_url=f"http://testserver:{migrated.ingress_port}",
        client=("192.168.178.50", 50000),
    ) as client:
        yield client


@pytest.fixture(autouse=True)
def no_supervisor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(TOKEN_ENV_VAR, raising=False)


def _post(client: TestClient, **headers: str) -> int:
    return client.post(WRITE_PATH, headers=headers, follow_redirects=False).status_code


def test_own_origin_is_allowed(ingress_client: TestClient) -> None:
    assert _post(ingress_client, origin="http://testserver:8000") == 303


def test_ingress_origin_of_home_assistant_is_allowed(ingress_client: TestClient) -> None:
    # Über Ingress ruft der Browser Home Assistant auf; der Proxy nennt den Host
    headers = {
        "origin": "http://homeassistant.local:8123",
        "x-forwarded-host": "homeassistant.local:8123",
    }

    assert _post(ingress_client, **headers) == 303


@pytest.mark.parametrize(
    "headers",
    [
        {"origin": "https://boese.example"},
        {"referer": "https://boese.example/seite"},
        {"origin": "null"},
        {"origin": "http://homeassistant.local:8123"},  # ohne passenden X-Forwarded-Host
    ],
)
def test_foreign_origin_is_rejected(
    ingress_client: TestClient, headers: dict[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    response = ingress_client.post(WRITE_PATH, headers=headers, follow_redirects=False)

    assert response.status_code == 403
    assert "fremden Seite" in response.text


def test_own_origin_is_allowed_behind_ingress_path(ingress_client: TestClient) -> None:
    assert _post(ingress_client, origin="http://homeassistant.local:8123", **INGRESS) == 303


@pytest.mark.parametrize(
    "headers",
    [
        {"origin": "https://boese.example"},
        {"referer": "https://boese.example/api/hassio_ingress/abc/"},
    ],
)
def test_foreign_origin_is_rejected_behind_ingress_path(
    ingress_client: TestClient, headers: dict[str, str]
) -> None:
    # Der Ingress-Pfad beginnt mit /api/, ist aber nicht die JSON-API
    assert _post(ingress_client, **headers, **INGRESS) == 403


@pytest.mark.parametrize("fetch_site", ["same-origin", "none"])
def test_own_fetch_site_is_allowed_behind_ingress_path(
    ingress_client: TestClient, fetch_site: str
) -> None:
    # So schickt der Browser ein Formular über Ingress: Home Assistant setzt
    # `Referrer-Policy: no-referrer`, darum `Origin: null` und kein `Referer` (Befund B23)
    headers = {"origin": "null", "sec-fetch-site": fetch_site, **INGRESS}

    assert _post(ingress_client, **headers) == 303


@pytest.mark.parametrize("fetch_site", ["cross-site", "same-site"])
def test_foreign_fetch_site_is_rejected(
    ingress_client: TestClient, fetch_site: str, caplog: pytest.LogCaptureFixture
) -> None:
    # Auch mit passendem `Origin`: `Sec-Fetch-Site` setzt nur der Browser
    headers = {"origin": "http://homeassistant.local:8123", "sec-fetch-site": fetch_site}

    with caplog.at_level("WARNING"):
        status = _post(ingress_client, **headers, **INGRESS)

    assert status == 403
    assert f"von Sec-Fetch-Site {fetch_site}, erwartet same-origin" in caplog.text


def test_null_origin_from_ingress_proxy_is_allowed(ingress_client: TestClient) -> None:
    # So schickt der Browser ein Formular über `http://<IP>:8123`: kein `Sec-Fetch-Site`
    # (nur bei HTTPS), wegen `Referrer-Policy: no-referrer` `Origin: null` (Befund B25)
    assert _post(ingress_client, origin="null", **INGRESS) == 303


def test_null_origin_from_elsewhere_is_rejected_and_logged(
    neighbour_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    # Die Ingress-Kopfzeilen kann jeder setzen; zählt nur, wenn der Ingress-Proxy sie schickt
    with caplog.at_level("WARNING"):
        status = _post(neighbour_client, origin="null", **INGRESS)

    assert status == 403
    assert "von null, erwartet homeassistant.local:8123" in caplog.text


def test_null_origin_on_api_port_is_rejected(api_client: TestClient) -> None:
    # Die Vollbild-App auf Port 8099 kommt nie über Ingress
    headers = {"origin": "null", **INGRESS}
    response = api_client.post(WRITE_PATH, headers=headers, follow_redirects=False)

    assert response.status_code == 403


def test_rejection_is_logged_with_expected_host(
    ingress_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("WARNING"):
        _post(ingress_client, origin="https://boese.example")

    assert "von boese.example, erwartet testserver:8000" in caplog.text


def test_requests_without_origin_are_allowed(ingress_client: TestClient) -> None:
    # Kein Browser (z. B. ein Skript): nichts zu prüfen
    assert _post(ingress_client) == 303


def test_reading_is_not_checked(ingress_client: TestClient) -> None:
    response = ingress_client.get(WRITE_PATH, headers={"origin": "https://boese.example"})

    assert response.status_code == 200


def test_api_is_not_checked(api_client: TestClient) -> None:
    # Die API nutzt einen Token im Kopf, keine Cookies
    response = api_client.post(
        "/api/v1/recipes",
        headers={"origin": "https://boese.example", "authorization": "Bearer test-token"},
    )

    assert response.status_code != 403
