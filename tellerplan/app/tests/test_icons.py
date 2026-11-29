import pytest
from fastapi.testclient import TestClient

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize(
    "path", ["/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/favicon.ico"]
)
def test_icons_on_app_port_without_login(api_client: TestClient, path: str) -> None:
    # Firefox auf dem iPhone holt das Symbol ohne Sitzung von der festen Adresse.
    response = api_client.get(path, follow_redirects=False)

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(PNG_SIGNATURE)


def test_icons_over_ingress(ingress_client: TestClient) -> None:
    assert ingress_client.get("/apple-touch-icon.png").status_code == 200


def test_manifest_lists_touch_icon(api_client: TestClient) -> None:
    manifest = api_client.get("/static/manifest.webmanifest").json()

    assert {"src": "icon-180.png", "sizes": "180x180", "type": "image/png"} in manifest["icons"]
