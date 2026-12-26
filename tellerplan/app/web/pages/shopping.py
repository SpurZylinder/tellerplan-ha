"""Seite „Einkaufsliste“: zwei Wochen Plan ab heute, ohne Vorratsartikel, an Bring.

Vor dem Senden steht die Prüfung (Schritt E1): Die Seite zeigt die Rezepte mit ihren
Portionen; man korrigiert Portionen, lässt Rezepte aus und bestätigt. Gesendet werden genau
die bestätigten Planeinträge, was inzwischen dazukam, bleibt offen.

Das Bestätigen startet das Senden im Hintergrund und zeigt sofort den Fortschritt;
die Seite fragt den Stand alle zwei Sekunden ab und zeigt am Ende das Ergebnis
(Befund K18: Vorher wartete der Klick, bis jeder Artikel bei Bring war, und der Browser
gab bei vielen Artikeln vorher auf). Solange gesendet wird, startet ein weiterer Klick
nichts Neues (Befund K19). Gesendet werden nur Rezepte, die noch nicht gesendet wurden;
„Alles erneut senden“ stellt alle zur Auswahl. Ohne Supervisor (lokal) gibt es nur die
Liste zum Kopieren.

„Bring-Liste prüfen“ liest nur: Funktionen der Liste und ihre offenen Einträge, als
Grundlage dafür, vorhandene Artikel künftig zu erweitern statt neu anzulegen.
"""

import json
import logging
import threading
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Form, Query, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

import clock
from db import get_session
from modules.planner.models import PlanEntry
from modules.planner.service import plan_horizon, set_servings
from modules.shopping.service import (
    BulkRule,
    ListItem,
    SendError,
    SendResult,
    ShoppingList,
    build_shopping_list,
    planned_writes,
    send_shopping_list,
)
from supervisor import (
    SupervisorError,
    call_service,
    call_service_with_response,
    get_core_state,
    supervisor_token,
)
from web.access import require_admin
from web.forms import SERVINGS_STEP, FormError, parse_servings, redirect_to
from web.templating import render

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/plan/shopping")
SessionDep = Annotated[Session, Depends(get_session)]

# Frist je Artikel; hängt Home Assistant, ist das Senden trotzdem nach absehbarer Zeit fertig
ITEM_TIMEOUT_SECONDS = 5.0
STATUS_NO_SUPERVISOR = "local"
STATUS_NO_LIST = "no-list"
STATUS_NOTHING_CHOSEN = "nothing-chosen"
ACTION_SEND = "send"
ACTION_RECALCULATE = "recalculate"
# So oft fragt die Seite während des Sendens nach dem Stand
POLL_SECONDS = 2
# Funktionen einer To-do-Liste in Home Assistant (TodoListEntityFeature)
TODO_FEATURES = {
    1: "Anlegen",
    2: "Löschen",
    4: "Ändern",
    8: "Verschieben",
    16: "Fälligkeitsdatum",
    32: "Fälligkeit mit Uhrzeit",
    64: "Beschreibung",
}
# So viele Zeichen der Rohantwort zeigt die Prüfung zum Kopieren
RAW_RESPONSE_LIMIT = 4000
# So viele offene Einträge zeigt die Prüfung als Beispiel
SAMPLE_ITEMS = 5

# Schützt das Starten: zwei Klicke gleichzeitig starten höchstens ein Senden
_start_lock = threading.Lock()


@dataclass
class SendJob:
    """Stand eines Sendens im Hintergrund; liegt in `app.state.shopping_job`."""

    target: str
    total: int = 0
    sent: int = 0
    done: bool = False
    result: SendResult | None = None
    error: str | None = None


@dataclass(frozen=True)
class CheckLine:
    """Ein Planeintrag in der Prüfung vor dem Senden."""

    entry: PlanEntry
    servings: str
    chosen: bool


@dataclass(frozen=True)
class BringCheck:
    """Ergebnis von „Bring-Liste prüfen“ (nur lesend)."""

    entity_id: str
    features: list[str] = field(default_factory=list)
    feature_flags: int | None = None
    open_items: list[dict[str, Any]] = field(default_factory=list)
    raw: str = ""
    error: str | None = None


@dataclass(frozen=True)
class HomeAssistantTodoList:
    """Eine To-do-Liste in Home Assistant (z. B. Bring) für das Senden der Einkaufsliste.

    Liest offene Einträge mit `todo.get_items`, legt mit `todo.add_item` an und ergänzt
    mit `todo.update_item`. Fehler des Supervisors kommen als SendError.
    """

    entity_id: str
    token: str

    def open_items(self) -> list[ListItem]:
        data = {"entity_id": self.entity_id, "status": "needs_action"}
        try:
            response = call_service_with_response(
                "todo", "get_items", data, self.token, timeout=ITEM_TIMEOUT_SECONDS
            )
        except SupervisorError as error:
            raise SendError(str(error)) from error
        items = response.get(self.entity_id, {}).get("items", [])
        return [
            ListItem(str(item.get("uid", "")), str(item["summary"]), item.get("description") or "")
            for item in items
            if isinstance(item, dict) and item.get("summary")
        ]

    def add(self, name: str, description: str) -> None:
        data = {"entity_id": self.entity_id, "item": name}
        if description:
            data["description"] = description
        self._call("add_item", data)

    def update(self, item: str, description: str) -> None:
        self._call(
            "update_item", {"entity_id": self.entity_id, "item": item, "description": description}
        )

    def _call(self, service: str, data: dict[str, str]) -> None:
        try:
            call_service("todo", service, data, self.token, timeout=ITEM_TIMEOUT_SECONDS)
        except SupervisorError as error:
            raise SendError(str(error)) from error


def _start_thread(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name="einkaufsliste", daemon=True).start()


def _job(app: FastAPI) -> SendJob | None:
    return getattr(app.state, "shopping_job", None)


def _shopping_list(
    app: FastAPI,
    session: Session,
    include_sent: bool = False,
    entry_ids: Collection[int] | None = None,
) -> ShoppingList:
    first, last = plan_horizon(clock.today())
    settings = app.state.settings
    bulk_rule = BulkRule(settings.pantry_buy_keywords, settings.pantry_max_grams)
    return build_shopping_list(
        session, first, last, settings.pantry_keywords, include_sent, entry_ids, bulk_rule
    )


def _servings_text(entry: PlanEntry) -> str:
    return f"{entry.servings:g}"


def _render_page(
    request: Request,
    session: Session,
    *,
    resend: bool = False,
    skip: Collection[int] = (),
    typed: Mapping[int, str] | None = None,
    **context: Any,
) -> HTMLResponse:
    """Die Seite mit der Prüfung; `skip` sind ausgelassene Einträge, `typed` eingegebene Portionen.

    Ausgelassen statt ausgewählt: Ein neu eingeplantes Rezept ist damit angehakt.
    """
    shopping = _shopping_list(request.app, session, resend)
    if skip:
        chosen = {entry.id for entry in shopping.candidates} - set(skip)
        shopping = _shopping_list(request.app, session, resend, chosen)
    lines = [
        CheckLine(
            entry=entry,
            servings=(typed or {}).get(entry.id, _servings_text(entry)),
            chosen=entry.id not in skip,
        )
        for entry in shopping.candidates
    ]
    defaults: dict[str, Any] = {"job": None, "outcome": None, "status": None, "check": None}
    return render(
        request,
        "plan/shopping.html",
        tab="plan",
        shopping=shopping,
        lines=lines,
        resend=resend,
        servings_step=SERVINGS_STEP,
        list_entity=request.app.state.settings.bring_list_entity,
        poll_seconds=POLL_SECONDS,
        can_check=supervisor_token() is not None,
        **(defaults | context),
    )


def _save_servings(candidates: list[PlanEntry], typed: Mapping[int, str], session: Session) -> None:
    """Übernimmt geänderte Portionen; bei einem Eingabefehler wird keine gespeichert."""
    changes: list[tuple[PlanEntry, float]] = []
    for entry in candidates:
        text = typed.get(entry.id)
        if text is None or text == _servings_text(entry):
            continue
        try:
            servings = parse_servings(text, required=True)
        except FormError as error:
            raise FormError(f"{entry.recipe.title}: {error}") from error
        assert servings is not None
        changes.append((entry, servings))
    for entry, servings in changes:
        set_servings(session, entry, servings)
    session.commit()


def _run_send(
    app: FastAPI, job: SendJob, token: str, include_sent: bool, entry_ids: Collection[int]
) -> None:
    """Sendet im Hintergrund mit eigener Datenbank-Sitzung und hält `job` aktuell."""
    try:
        with app.state.session_factory() as session:
            shopping = _shopping_list(app, session, include_sent, entry_ids)
            job.total = planned_writes(shopping)
            todo = HomeAssistantTodoList(job.target, token)

            def progress(written: int) -> None:
                job.sent = written

            job.result = send_shopping_list(
                session, shopping, todo, job.target, progress, checkpoint=session.commit
            )
            session.commit()
    except Exception:
        logger.exception("Einkaufsliste: Senden abgebrochen")
        job.error = "Das Senden ist unerwartet abgebrochen; Details im Protokoll des Add-ons."
    finally:
        job.done = True


@router.get("", response_class=HTMLResponse)
def shopping_page(
    request: Request,
    session: SessionDep,
    status: str | None = None,
    resend: bool = False,
    skip: Annotated[list[int] | None, Query()] = None,
) -> HTMLResponse:
    job = _job(request.app)
    outcome = None
    if job is not None and job.done:
        # Das Ergebnis erscheint einmal; danach ist der Auftrag vergessen
        outcome = job
        request.app.state.shopping_job = None
    return _render_page(
        request,
        session,
        resend=resend,
        skip=skip or (),
        job=job if job is not None and not job.done else None,
        outcome=outcome,
        status=status,
    )


@router.get("/status", response_class=HTMLResponse)
def shopping_status(request: Request) -> Response:
    """Fortschritt für die Seite; ist das Senden fertig, lädt sie neu und zeigt das Ergebnis."""
    job = _job(request.app)
    if job is None or job.done:
        return Response(status_code=200, headers={"HX-Refresh": "true"})
    return render(request, "plan/_shopping_job.html", job=job, poll_seconds=POLL_SECONDS)


@router.post("", response_model=None)
def shopping_send(
    request: Request,
    session: SessionDep,
    listed: Annotated[list[int] | None, Form()] = None,
    servings: Annotated[list[str] | None, Form()] = None,
    chosen: Annotated[list[int] | None, Form()] = None,
    action: Annotated[str, Form()] = ACTION_RECALCULATE,
    resend: Annotated[bool, Form()] = False,
) -> Response:
    """Prüfung absenden: Portionen speichern, dann neu rechnen oder die Auswahl senden.

    `listed` und `servings` gehören paarweise zusammen; `chosen` sind die angehakten Einträge.
    Ohne `action=send` wird nie gesendet.
    """
    app = request.app
    ids = listed or []
    typed = dict(zip(ids, servings or [], strict=False))
    confirmed = set(chosen or []) & set(ids)
    skip = [entry_id for entry_id in ids if entry_id not in confirmed]
    back: dict[str, str | list[str]] = {"skip": [str(entry_id) for entry_id in skip]}
    if resend:
        back["resend"] = "true"

    with _start_lock:
        running = _job(app)
        if running is not None and not running.done:
            # Auch keine Portionen ändern: Das laufende Senden rechnet noch mit ihnen
            logger.info("Einkaufsliste: Senden läuft schon, kein zweiter Start")
            return redirect_to(request, "shopping_page")
        try:
            candidates = _shopping_list(app, session, resend).candidates
            _save_servings(candidates, typed, session)
        except FormError as error:
            return _render_page(
                request, session, resend=resend, skip=skip, typed=typed, error=str(error)
            )
        if action != ACTION_SEND:
            return redirect_to(request, "shopping_page", query=back)

        token = supervisor_token()
        entity_id = app.state.settings.bring_list_entity
        problem = None
        if token is None:
            problem = STATUS_NO_SUPERVISOR
        elif not entity_id:
            problem = STATUS_NO_LIST
        elif not confirmed:
            problem = STATUS_NOTHING_CHOSEN
        if token is None or problem is not None:
            return redirect_to(request, "shopping_page", query=back | {"status": problem or ""})
        job = SendJob(target=entity_id)
        app.state.shopping_job = job
        run = getattr(app.state, "run_in_background", _start_thread)
        run(lambda: _run_send(app, job, token, resend, confirmed))
    return redirect_to(request, "shopping_page")


def check_bring_list(entity_id: str, token: str) -> BringCheck:
    """Liest Funktionen und offene Einträge der Liste; ändert nichts."""
    try:
        state = get_core_state(entity_id, token)
        flags = state.get("attributes", {}).get("supported_features")
        response = call_service_with_response(
            "todo", "get_items", {"entity_id": entity_id, "status": "needs_action"}, token
        )
    except SupervisorError as error:
        return BringCheck(entity_id=entity_id, error=str(error))
    items = response.get(entity_id, {}).get("items", [])
    features = (
        [name for bit, name in TODO_FEATURES.items() if flags & bit]
        if isinstance(flags, int)
        else []
    )
    raw = json.dumps(
        {"supported_features": flags, "service_response": response}, ensure_ascii=False, indent=2
    )
    return BringCheck(
        entity_id=entity_id,
        features=features,
        feature_flags=flags if isinstance(flags, int) else None,
        open_items=[item for item in items if isinstance(item, dict)][:SAMPLE_ITEMS]
        if isinstance(items, list)
        else [],
        raw=raw[:RAW_RESPONSE_LIMIT],
    )


@router.post("/check", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def shopping_check(request: Request, session: SessionDep) -> HTMLResponse:
    token = supervisor_token()
    entity_id = request.app.state.settings.bring_list_entity
    if token is None or not entity_id:
        status = STATUS_NO_SUPERVISOR if token is None else STATUS_NO_LIST
        return _render_page(request, session, status=status)
    check = check_bring_list(entity_id, token)
    logger.info(
        "Bring-Liste geprüft: Funktionen %s, %d offene Einträge gelesen, Fehler: %s",
        check.feature_flags,
        len(check.open_items),
        check.error or "keiner",
    )
    return _render_page(request, session, check=check)
