import pytest
from fastapi.testclient import TestClient

from main import create_app
from settings import Settings
from supervisor import TOKEN_ENV_VAR

AUTH = {"Authorization": "Bearer test-token"}


def test_ingress_serves_pages_without_login(ingress_client: TestClient) -> None:
    response = ingress_client.get("/")

    assert response.status_code == 200
    assert "Frühstück" in response.text


INGRESS = {"X-Ingress-Path": "/api/hassio_ingress/abc"}


@pytest.mark.parametrize("headers", [{}, INGRESS, {**INGRESS, **AUTH}])
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/recipes",
        "/api/v1/health",
        "/api/docs",
        "/api/openapi.json",
        "/api/hassio_ingress/abc/api/v1/recipes",
    ],
)
def test_ingress_does_not_serve_api_in_addon(
    ingress_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    headers: dict[str, str],
) -> None:
    # Über Ingress prüfte die API weder Token noch `allowed_users` (Befund B16)
    monkeypatch.setenv(TOKEN_ENV_VAR, "supervisor-token")

    response = ingress_client.get(path, headers=headers)

    assert response.status_code == 403
    assert "8099" in response.json()["detail"]


def test_ingress_pages_still_work_in_addon(
    ingress_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(TOKEN_ENV_VAR, "supervisor-token")

    assert ingress_client.get("/recipes", headers=INGRESS).status_code == 200
    assert ingress_client.get("/static/tokens.css", headers=INGRESS).status_code == 200


def test_api_is_open_on_page_port_only_without_supervisor(
    ingress_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Lokal beim Entwickeln: auch /api/docs im Browser
    monkeypatch.delenv(TOKEN_ENV_VAR, raising=False)

    assert ingress_client.get("/api/v1/health").json() == {"status": "ok", "database": "ok"}
    assert ingress_client.get("/api/docs").status_code == 200


def test_ingress_path_prefixes_static_urls(ingress_client: TestClient) -> None:
    response = ingress_client.get("/", headers=INGRESS)

    assert "/api/hassio_ingress/abc/static/tokens.css" in response.text


@pytest.mark.parametrize(
    "path",
    [
        "/static/tokens.css",
        "/static/app.css",
        "/static/vendor/htmx.min.js",
        "/",
        "/plan",
        "/recipes",
        "/settings",
        "/foods/search?q=skyr",
    ],
)
def test_ingress_serves_everything_behind_prefix(ingress_client: TestClient, path: str) -> None:
    # Home Assistant schickt den Pfad ohne Präfix und das Präfix im Header.
    assert ingress_client.get(path, headers=INGRESS).status_code == 200


def test_ingress_redirects_keep_prefix(ingress_client: TestClient) -> None:
    response = ingress_client.post(
        "/recipes/new",
        data={"title": "Chili", "servings": "2"},
        headers=INGRESS,
        follow_redirects=False,
    )

    assert response.headers["location"].startswith("/api/hassio_ingress/abc/recipes/")


def test_api_port_requires_token(api_client: TestClient) -> None:
    assert api_client.get("/api/v1/health").status_code == 401
    assert (
        api_client.get("/api/v1/health", headers={"Authorization": "Bearer falsch"}).status_code
        == 401
    )
    assert api_client.get("/api/v1/health", headers=AUTH).status_code == 200


def test_api_token_does_not_open_pages(api_client: TestClient) -> None:
    # Seiten auf dem API-Port sind die Vollbild-App: Anmeldung über Home Assistant, kein Token.
    response = api_client.get("/", headers=AUTH, follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/auth/login"


def test_api_port_locked_without_configured_token(settings: Settings) -> None:
    unconfigured = settings.model_copy(update={"api_token": ""})
    client = TestClient(create_app(unconfigured), base_url=f"http://testserver:{settings.api_port}")

    assert client.get("/api/v1/health", headers={"Authorization": "Bearer "}).status_code == 503
