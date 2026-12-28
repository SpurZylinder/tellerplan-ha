"""Zugriffsregeln je Port.

- Ingress-Port: kein eigenes Login; im Add-on nur Anfragen vom Ingress-Proxy
  von Home Assistant, damit andere Add-ons im internen Netz nicht hineinkommen.
  Die JSON-API gibt es dort nicht, sie prüft weder Benutzer noch `allowed_users`.
  Lokal ohne Supervisor ist beides offen (auch `/api/docs` im Browser).
- API-Port: `/api/…` nur mit `Authorization: Bearer <api_token>`; alle anderen
  Pfade sind die Vollbild-App, deren Seiten die Anmeldung über Home Assistant
  verlangen (`web.access.require_login`).
- Beide Ports: Schreibende Anfragen der Oberfläche (POST, PUT, PATCH, DELETE) nur von
  der eigenen Seite (`SameOriginMiddleware`, Befund C-H).
"""

import logging
import secrets
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from settings import Settings
from supervisor import supervisor_token

logger = logging.getLogger(__name__)

API_PREFIX = "/api/"
INGRESS_PATH_HEADER = "x-ingress-path"
# Host, den der Browser über Ingress aufgerufen hat (Home Assistant), vom Proxy gesetzt
FORWARDED_HOST_HEADER = "x-forwarded-host"
# Methoden, die etwas ändern; nur sie brauchen den Schutz vor fremden Seiten
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
# Vom Browser gesetzt und nicht fälschbar, aber nur an sichere Adressen (HTTPS, localhost);
# Home Assistant über `http://<IP>:8123` bekommt sie nicht (Befund B25)
FETCH_SITE_HEADER = "sec-fetch-site"
# Eigene Seite („same-origin“) oder vom Benutzer selbst aufgerufen („none“)
OWN_FETCH_SITES = {"same-origin", "none"}
# Kopfzeilen, mit denen Home Assistant über Ingress den Benutzer nennt
REMOTE_USER_PREFIX = b"x-remote-user-"
# Absender aller Ingress-Anfragen im internen Netz von Home Assistant
INGRESS_PROXY_IP = "172.30.32.2"
# Im Scope gesetzt, wenn die Anfrage nachweislich vom Ingress-Proxy kommt (Befund B25)
VIA_INGRESS_KEY = "tellerplan.via_ingress"
# Herkunft, die der Browser bei `Referrer-Policy: no-referrer` für Formulare schickt
NULL_ORIGIN = "null"


class PortAccessMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if _server_port(scope) == self.settings.api_port:
            _drop_remote_user_headers(scope)
            rejection = self._reject_api_request(scope)
        else:
            _apply_ingress_root_path(scope)
            scope[VIA_INGRESS_KEY] = _from_ingress_proxy(scope)
            rejection = _reject_foreign_ingress(scope) or _reject_api_over_ingress(
                scope, self.settings.api_port
            )
        if rejection is not None:
            await rejection(scope, receive, send)
            return

        await self.app(scope, receive, send)

    def _reject_api_request(self, scope: Scope) -> JSONResponse | None:
        """Antwort für unzulässige API-Anfragen; Seiten der Vollbild-App gehen durch."""
        if not _is_api_request(scope):
            return None
        if not self.settings.api_token:
            return JSONResponse({"detail": "API-Token ist nicht konfiguriert"}, status_code=503)
        if not _has_valid_token(Headers(scope=scope), self.settings.api_token):
            return JSONResponse(
                {"detail": "Ungültiger oder fehlender Token"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        return None


class SameOriginMiddleware:
    """Schreibende Anfragen der Oberfläche nur von der eigenen Seite (Schutz vor CSRF).

    Ohne diese Prüfung könnte eine fremde Webseite ein Formular an Tellerplan schicken,
    und der Browser hängte die Anmeldung (Sitzungs-Cookie, HA-Sitzung über Ingress) an.
    Zuerst zählt `Sec-Fetch-Site`: Nur die eigene Seite ist erlaubt (B23). Der Browser
    schickt sie nur an HTTPS-Adressen. Sonst zählt `Origin` (sonst `Referer`); passt
    dessen Host nicht zum eigenen, wird abgelehnt. Über Ingress zählt der Host, den der
    Browser bei Home Assistant aufgerufen hat (`X-Forwarded-Host`).

    Home Assistant setzt `Referrer-Policy: no-referrer`, darum schickt der Browser bei
    Formularen über Ingress `Origin: null`. Das ist nur erlaubt, wenn die Anfrage vom
    Ingress-Proxy kommt (Befund B25): Ihn erreicht eine fremde Seite nicht mit der
    Anmeldung, denn Home Assistant setzt sein Ingress-Cookie mit `SameSite=Strict`.

    Die JSON-API ist ausgenommen: Sie nutzt einen Token im Kopf, keine Cookies. Ohne
    alle drei Kopfzeilen (kein Browser, z. B. ein Skript) gibt es nichts zu prüfen.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not _same_origin(scope):
            response = PlainTextResponse("Anfrage von einer fremden Seite abgelehnt", 403)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def _same_origin(scope: Scope) -> bool:
    if scope["method"] not in UNSAFE_METHODS or _is_api_request(scope):
        return True
    headers = Headers(scope=scope)
    fetch_site = headers.get(FETCH_SITE_HEADER)
    if fetch_site:
        if fetch_site.casefold() in OWN_FETCH_SITES:
            return True
        _log_rejection(scope, f"Sec-Fetch-Site {fetch_site}", "same-origin")
        return False
    source = headers.get("origin") or headers.get("referer")
    if not source:
        return True
    if source == NULL_ORIGIN and scope.get(VIA_INGRESS_KEY):
        return True
    source_host = NULL_ORIGIN if source == NULL_ORIGIN else urlsplit(source).netloc.casefold()
    allowed = {
        host.casefold()
        for host in (headers.get("host"), headers.get(FORWARDED_HOST_HEADER))
        if host
    }
    if source_host in allowed:
        return True
    _log_rejection(scope, source_host or "?", ", ".join(sorted(allowed)) or "?")
    return False


def _log_rejection(scope: Scope, source: str, expected: str) -> None:
    logger.warning(
        "Schreibende Anfrage abgelehnt: %s %s von %s, erwartet %s",
        scope["method"],
        scope["path"],
        source,
        expected,
    )


def _is_api_request(scope: Scope) -> bool:
    """True für die JSON-API, nicht für Seiten hinter `/api/hassio_ingress/…` (Befund B15)."""
    return scope["path"].removeprefix(scope.get("root_path", "")).startswith(API_PREFIX)


def _reject_api_over_ingress(scope: Scope, api_port: int) -> JSONResponse | None:
    """Im Add-on gibt es die API nur auf ihrem Port mit Token; erst nach dem Ingress-Pfad prüfen."""
    if supervisor_token() is None or not _is_api_request(scope):
        return None
    return JSONResponse(
        {"detail": f"Die API gibt es nur auf Port {api_port} mit Token"}, status_code=403
    )


def _from_ingress_proxy(scope: Scope) -> bool:
    """Über Ingress: Pfad von Home Assistant im Kopf und Absender ist der Ingress-Proxy."""
    client = scope.get("client")
    from_proxy = client is not None and client[0] == INGRESS_PROXY_IP
    return from_proxy and bool(Headers(scope=scope).get(INGRESS_PATH_HEADER))


def _reject_foreign_ingress(scope: Scope) -> PlainTextResponse | None:
    """Im Add-on darf nur Home Assistant den Ingress-Port ansprechen; lokal jeder."""
    if supervisor_token() is None:
        return None
    client = scope.get("client")
    if client is not None and client[0] == INGRESS_PROXY_IP:
        return None
    return PlainTextResponse("Nur über Home Assistant erreichbar", status_code=403)


def _drop_remote_user_headers(scope: Scope) -> None:
    """Auf dem Port der Vollbild-App kommt niemand über den Ingress-Proxy.

    Die Kopfzeilen `X-Remote-User-*` könnte dort jeder im Heimnetz selbst setzen und sich
    so als anderer Benutzer ausgeben; sie werden entfernt, bevor die App sie sieht.
    """
    scope["headers"] = [
        (name, value)
        for name, value in scope.get("headers", [])
        if not name.lower().startswith(REMOTE_USER_PREFIX)
    ]


def _server_port(scope: Scope) -> int | None:
    server = scope.get("server")
    return server[1] if server else None


def _has_valid_token(headers: Headers, expected: str) -> bool:
    scheme, _, token = headers.get("authorization", "").partition(" ")
    return scheme.lower() == "bearer" and secrets.compare_digest(token.encode(), expected.encode())


def _apply_ingress_root_path(scope: Scope) -> None:
    """Setzt den Ingress-Präfix als root_path, damit erzeugte URLs stimmen.

    Laut ASGI enthält `path` den `root_path`; Starlette schneidet ihn beim Routing
    wieder ab. Home Assistant schickt den Pfad ohne Präfix, also wird er ergänzt.
    Ohne das findet z. B. die eingehängte `/static`-App ihre Dateien nicht.
    """
    ingress_path = Headers(scope=scope).get(INGRESS_PATH_HEADER)
    if not ingress_path:
        return
    root_path = ingress_path.rstrip("/")
    scope["root_path"] = root_path
    if not scope["path"].startswith(root_path + "/"):
        scope["path"] = root_path + scope["path"]
        if scope.get("raw_path") is not None:
            scope["raw_path"] = root_path.encode() + scope["raw_path"]
