"""Seite „Einstellungen“: eigene Tagesziele, Optionen, Cookidoo, Einstieg zu den Lebensmitteln.

Eigene Tagesziele hat jeder Benutzer in der Datenbank (`modules.users.goals`). Die
Optionen (Vorgabeziele, Einkaufsliste) bleiben Add-on-Optionen (options.json); die
Seite schreibt sie nur zurück, und nur Verwalter dürfen das.
Die Cookidoo-Verbindung ist keine Option: Sie besteht aus Tokens in einer Datei neben
der Datenbank, E-Mail und Passwort werden nur für die Anmeldung weitergereicht.
"""

import logging
import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

import clock
from cookidoo import CalendarRecipe, CookidooAccount, CookidooError
from ha_users import Probe, core_users, oauth_current_user, remote_user_headers, supervisor_users
from modules.diary.service import assign_unowned, count_unowned
from modules.planner.service import PLAN_DAYS_AHEAD, plan_horizon
from modules.users.goals import Goals, set_goals
from modules.users.service import known_users
from settings import (
    TODO_ENTITY_PATTERN,
    OptionsFileError,
    Settings,
    option_range,
    save_options,
)
from supervisor import SupervisorError, supervisor_token
from web.access import current_user, is_standalone, require_admin, server_url
from web.forms import FormError, clean_text, redirect_to, required_number
from web.goals import user_goals
from web.templating import render

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/settings")


@dataclass(frozen=True)
class GoalField:
    # Name der Option (Vorgabe) und des Feldes in `Goals` (eigene Ziele)
    name: str
    goal_attr: str
    label: str
    unit: str

    @property
    def minimum(self) -> float:
        return option_range(self.name)[0]

    @property
    def maximum(self) -> float:
        return option_range(self.name)[1]


GOAL_FIELDS = (
    GoalField("daily_kcal_limit", "kcal", "Tageslimit", "kcal"),
    GoalField("protein_goal_g", "protein_g", "Eiweiß", "g"),
    GoalField("fat_goal_g", "fat_g", "Fett", "g"),
    GoalField("carbs_goal_g", "carbs_g", "Kohlenhydrate", "g"),
)


def cookidoo_account(settings: Settings) -> CookidooAccount:
    return CookidooAccount(settings.cookidoo_token_path, settings.cookidoo_locale)


def _render(
    request: Request,
    values: dict[str, Any],
    error: str | None = None,
    saved: bool = False,
    cookidoo_error: str | None = None,
    cookidoo_email: str = "",
    cookidoo_check: list[CalendarRecipe] | None = None,
    user_probes: list[Probe] | None = None,
    diary_message: str | None = None,
    goal_texts: dict[str, str] | None = None,
    goal_error: str | None = None,
    goals_saved: bool = False,
) -> HTMLResponse:
    settings = request.app.state.settings
    with request.app.state.session_factory() as session:
        unowned = count_unowned(session)
        users = [(user.id, user.name) for user in known_users(session)]
        mine = user_goals(request, session, clock.today())
    if goal_texts is None:
        goal_texts = {f.goal_attr: str(getattr(mine.goals, f.goal_attr)) for f in GOAL_FIELDS}
    return render(
        request,
        "settings.html",
        fields=GOAL_FIELDS,
        values=values,
        error=error,
        saved=saved,
        in_addon=supervisor_token() is not None,
        cookidoo_user=cookidoo_account(settings).username(),
        cookidoo_locale=settings.cookidoo_locale,
        cookidoo_error=cookidoo_error,
        cookidoo_email=cookidoo_email,
        cookidoo_check=cookidoo_check,
        cookidoo_check_days=PLAN_DAYS_AHEAD + 1,
        user_probes=user_probes,
        unowned_entries=unowned,
        known_users=users,
        diary_message=diary_message,
        goal_values=goal_texts,
        own_goals=mine.own,
        goal_error=goal_error,
        goals_saved=goals_saved,
    )


@router.post("/diary-owner", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def diary_owner(request: Request, user_id: Annotated[str, Form()] = "") -> HTMLResponse:
    """Gibt alle Tagebucheinträge von vor 0.5.12 (ohne Besitzer) einem bekannten Benutzer."""
    settings = request.app.state.settings
    with request.app.state.session_factory() as session:
        users = {user.id: user.name for user in known_users(session)}
        if user_id not in users:
            return _render(
                request, _current_values(settings), diary_message="Bitte einen Benutzer wählen."
            )
        moved = assign_unowned(session, user_id)
        session.commit()
    logger.info("Tagebuch: %d Einträge ohne Besitzer zugeordnet", moved)
    message = f"{moved} Einträge gehören jetzt {users[user_id]}."
    return _render(request, _current_values(settings), diary_message=message)


@router.post("/users", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def users_check(request: Request) -> HTMLResponse:
    """Erkundung B1: Wie erfährt Tellerplan, wer die Seite öffnet und wer Admin ist? Nur lesend."""
    probes: list[Probe] = []
    if is_standalone(request):
        web_session = getattr(request.state, "web_session", None)
        if web_session is not None:
            probes.append(
                oauth_current_user(
                    server_url(request), web_session.client_id, web_session.refresh_token
                )
            )
    else:
        probes.append(remote_user_headers(request.headers))
    token = supervisor_token()
    if token is not None:
        probes.append(supervisor_users(token))
        probes.append(core_users(token))
    logger.info(
        "Benutzer geprüft: %s",
        ", ".join(f"{probe.label} {'ok' if probe.ok else 'Fehler'}" for probe in probes) or "-",
    )
    settings = request.app.state.settings
    return _render(request, _current_values(settings), user_probes=probes)


def _current_values(settings: Settings) -> dict[str, Any]:
    values = {field.name: getattr(settings, field.name) for field in GOAL_FIELDS}
    values["pantry_keywords"] = "\n".join(settings.pantry_keywords)
    values["bring_list_entity"] = settings.bring_list_entity
    return values


def _parse_whole_number(option: str, label: str, unit: str, text: str) -> int:
    """Ganze Zahl im Wertebereich der Option."""
    number = required_number(text, label, unit=unit)
    if not number.is_integer():
        raise FormError(f"{label} muss eine ganze Zahl sein.")
    minimum, maximum = option_range(option)
    if not minimum <= number <= maximum:
        raise FormError(f"{label} muss zwischen {minimum:g} und {maximum:g} {unit} liegen.")
    return int(number)


def _parse_goal(field: GoalField, text: str) -> int:
    return _parse_whole_number(field.name, field.label, field.unit, text)


def _parse_keywords(text: str) -> list[str]:
    """Ein Stichwort pro Zeile oder durch Kommas getrennt; doppelte fallen weg."""
    words = (word.strip().casefold() for word in re.split(r"[,\n]", text))
    return list(dict.fromkeys(word for word in words if word))


def _parse_list_entity(text: str) -> str:
    entity = clean_text(text) or ""
    if not re.fullmatch(TODO_ENTITY_PATTERN, entity):
        raise FormError("Bring-Liste muss eine To-do-Entität sein, z. B. todo.furth.")
    return entity


def _changed(settings: Settings, submitted: dict[str, Any]) -> dict[str, Any]:
    """Nur Felder, die anders sind als auf der angezeigten Seite.

    Die Seite schickt immer alle Felder. Unverändert Mitgeschicktes darf eine Änderung,
    die inzwischen in Home Assistant gemacht wurde, nicht überschreiben.
    """
    return {name: value for name, value in submitted.items() if getattr(settings, name) != value}


@router.get("", response_class=HTMLResponse)
def settings_page(request: Request, saved: bool = False, goals_saved: bool = False) -> HTMLResponse:
    values = _current_values(request.app.state.settings)
    return _render(request, values, saved=saved, goals_saved=goals_saved)


@router.post("/goals", response_model=None)
def goals_save(
    request: Request,
    kcal: Annotated[str, Form()] = "",
    protein_g: Annotated[str, Form()] = "",
    fat_g: Annotated[str, Form()] = "",
    carbs_g: Annotated[str, Form()] = "",
) -> Response:
    """Eigene Tagesziele des Benutzers; gelten ab heute, vergangene Tage bleiben."""
    texts = {"kcal": kcal, "protein_g": protein_g, "fat_g": fat_g, "carbs_g": carbs_g}
    try:
        parsed = {f.goal_attr: _parse_goal(f, texts[f.goal_attr]) for f in GOAL_FIELDS}
    except FormError as error:
        values = _current_values(request.app.state.settings)
        return _render(request, values, goal_texts=texts, goal_error=str(error))
    with request.app.state.session_factory() as session:
        set_goals(session, current_user(request).id, clock.today(), Goals(**parsed))
        session.commit()
    return redirect_to(request, "settings_page", query={"goals_saved": "1"}, anchor="#ziele")


@router.post("", response_model=None, dependencies=[Depends(require_admin)])
def settings_save(
    request: Request,
    daily_kcal_limit: Annotated[str, Form()] = "",
    protein_goal_g: Annotated[str, Form()] = "",
    fat_goal_g: Annotated[str, Form()] = "",
    carbs_goal_g: Annotated[str, Form()] = "",
    pantry_keywords: Annotated[str, Form()] = "",
    bring_list_entity: Annotated[str, Form()] = "",
) -> Response:
    texts = {
        "daily_kcal_limit": daily_kcal_limit,
        "protein_goal_g": protein_goal_g,
        "fat_goal_g": fat_goal_g,
        "carbs_goal_g": carbs_goal_g,
        "pantry_keywords": pantry_keywords,
        "bring_list_entity": bring_list_entity,
    }
    try:
        submitted: dict[str, Any] = {
            field.name: _parse_goal(field, texts[field.name]) for field in GOAL_FIELDS
        }
        submitted["pantry_keywords"] = _parse_keywords(pantry_keywords)
        submitted["bring_list_entity"] = _parse_list_entity(bring_list_entity)
        changes = _changed(request.app.state.settings, submitted)
        request.app.state.settings = save_options(request.app.state.options_file, changes)
    except (FormError, OptionsFileError) as error:
        return _render(request, texts, error=str(error))
    except SupervisorError as error:
        message = f"Home Assistant hat die Werte nicht übernommen: {error}"
        return _render(request, texts, error=message)
    return redirect_to(request, "settings_page", query={"saved": "1"})


def _render_pantry(
    request: Request,
    chosen: Collection[str],
    max_grams: str,
    error: str | None = None,
    saved: bool = False,
) -> HTMLResponse:
    keywords = _pantry_choices(request.app.state.settings)
    return render(
        request,
        "settings_pantry.html",
        keywords=[(keyword, keyword in chosen) for keyword in keywords],
        max_grams=max_grams,
        error=error,
        saved=saved,
    )


def _pantry_choices(settings: Settings) -> list[str]:
    """Die Vorratsliste wie auf der Einstellseite geschrieben, ohne Doppelte."""
    return _parse_keywords("\n".join(settings.pantry_keywords))


@router.get("/pantry", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def pantry_page(request: Request, saved: bool = False) -> HTMLResponse:
    """Vorratsliste zum Anhaken: Was kommt in großen Mengen doch auf die Einkaufsliste?"""
    settings = request.app.state.settings
    chosen = {keyword.strip().casefold() for keyword in settings.pantry_buy_keywords}
    return _render_pantry(request, chosen, str(settings.pantry_max_grams), saved=saved)


@router.post("/pantry", response_model=None, dependencies=[Depends(require_admin)])
def pantry_save(
    request: Request,
    chosen: Annotated[list[str] | None, Form()] = None,
    max_grams: Annotated[str, Form()] = "",
) -> Response:
    settings = request.app.state.settings
    keywords = [keyword for keyword in _pantry_choices(settings) if keyword in (chosen or [])]
    try:
        submitted = {
            "pantry_buy_keywords": keywords,
            "pantry_max_grams": _parse_whole_number("pantry_max_grams", "Grenze", "g", max_grams),
        }
        changes = _changed(settings, submitted)
        request.app.state.settings = save_options(request.app.state.options_file, changes)
    except (FormError, OptionsFileError) as error:
        return _render_pantry(request, keywords, max_grams, error=str(error))
    except SupervisorError as error:
        message = f"Home Assistant hat die Werte nicht übernommen: {error}"
        return _render_pantry(request, keywords, max_grams, error=message)
    return redirect_to(request, "pantry_page", query={"saved": "1"})


@router.post("/cookidoo", response_model=None, dependencies=[Depends(require_admin)])
def cookidoo_connect(
    request: Request,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
) -> Response:
    """Meldet bei Cookidoo an; gespeichert werden nur die Tokens, nie das Passwort."""
    values = _current_values(request.app.state.settings)
    if not email.strip() or not password:
        return _render(
            request,
            values,
            cookidoo_error="Bitte E-Mail und Passwort angeben.",
            cookidoo_email=email,
        )
    try:
        cookidoo_account(request.app.state.settings).connect(email.strip(), password)
    except CookidooError as error:
        return _render(request, values, cookidoo_error=str(error), cookidoo_email=email)
    return redirect_to(request, "settings_page", anchor="#cookidoo")


@router.post("/cookidoo/check", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def cookidoo_check(request: Request) -> HTMLResponse:
    """Liest die nächsten Tage aus „Meine Woche“, ohne etwas zu ändern."""
    settings = request.app.state.settings
    values = _current_values(settings)
    first, last = plan_horizon(clock.today())
    try:
        recipes = cookidoo_account(settings).read_calendar(first, last)
    except CookidooError as error:
        return _render(request, values, cookidoo_error=str(error))
    return _render(request, values, cookidoo_check=recipes)


@router.post("/cookidoo/disconnect", response_model=None, dependencies=[Depends(require_admin)])
def cookidoo_disconnect(request: Request) -> Response:
    cookidoo_account(request.app.state.settings).disconnect()
    return redirect_to(request, "settings_page", anchor="#cookidoo")
