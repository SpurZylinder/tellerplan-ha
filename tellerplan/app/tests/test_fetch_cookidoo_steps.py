"""Hilfsskript: Kochschritte für vorhandene Cookidoo-Rezepte nachholen (ohne Netzwerk)."""

from collections.abc import Iterator
from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from cookidoo import RecipeSteps
from db import create_db_engine, create_session_factory
from factories import FakeCalendar, make_food, make_recipe
from modules.diary.service import log_recipe
from modules.recipes.models import COOKIDOO_SOURCE, Recipe
from modules.recipes.service import create_placeholder, get_recipe
from scripts import fetch_cookidoo_steps
from scripts.fetch_cookidoo_steps import fill_steps
from settings import Settings

STEPS = [("", ["Zwiebel <nobr>3 Sek./Stufe 5</nobr> zerkleinern.", "Öl zugeben."])]


@pytest.fixture
def sessions(migrated: Settings) -> Iterator[sessionmaker[Session]]:
    engine = create_db_engine(migrated)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    pauses: list[float] = []
    monkeypatch.setattr(fetch_cookidoo_steps.time, "sleep", pauses.append)
    return pauses


def _cookidoo_recipe(
    session: Session, rid: str, title: str, instructions: str | None = None
) -> Recipe:
    recipe = make_recipe(
        session, title, ingredients=[(make_food(session, f"Zutat {rid}"), 100, "g")]
    )
    recipe.source, recipe.source_id, recipe.instructions = COOKIDOO_SOURCE, rid, instructions
    return recipe


def _steps(pages: FakeCalendar, rid: str) -> None:
    pages.steps[rid] = [(group, list(lines)) for group, lines in STEPS]


def test_only_recipes_without_steps_are_fetched_and_filled(
    session: Session, sessions: sessionmaker[Session]
) -> None:
    empty = _cookidoo_recipe(session, "r1", "Rezept r1")
    blank = _cookidoo_recipe(session, "r2", "Rezept r2", "  \n ")
    kept = _cookidoo_recipe(session, "r3", "Rezept r3", "Beim Kochen verbessert.")
    own = make_recipe(session, "Eigenes Rezept", ingredients=[(make_food(session, "Mehl"), 1, "g")])
    placeholder = create_placeholder(session, "r4", "Rezept r4", "https://cookidoo.de/r4")
    session.commit()
    pages = FakeCalendar()
    for rid in ("r1", "r2", "r3", "r4"):
        _steps(pages, rid)

    report = fill_steps(sessions, pages)

    assert pages.step_requests == ["r1", "r2"]
    assert [c.title for c in report.filled] == ["Rezept r1", "Rezept r2"]
    session.expire_all()
    assert empty.instructions == "Zwiebel 3 Sek./Stufe 5 zerkleinern.\nÖl zugeben."
    assert blank.instructions == empty.instructions
    assert kept.instructions == "Beim Kochen verbessert."
    assert own.instructions is None and placeholder.instructions is None


def test_nothing_but_the_steps_changes(session: Session, sessions: sessionmaker[Session]) -> None:
    recipe = _cookidoo_recipe(session, "r1", "Rezept r1")
    recipe.category, recipe.note, recipe.servings = "Hauptgericht", "Notiz", 3
    entry = log_recipe(session, "u1", date(2026, 12, 1), "Mittag", recipe, 1)
    snapshot = (entry.kcal, entry.label)
    session.commit()
    pages = FakeCalendar()
    _steps(pages, "r1")

    fill_steps(sessions, pages)

    session.expire_all()
    stored = get_recipe(session, recipe.id)
    assert stored is not None
    assert (stored.title, stored.servings, stored.category, stored.note) == (
        "Rezept r1",
        3,
        "Hauptgericht",
        "Notiz",
    )
    assert [line.raw_text for line in stored.ingredients] == [
        line.raw_text for line in recipe.ingredients
    ]
    assert (entry.kcal, entry.label) == snapshot


def test_dry_run_fetches_and_writes_nothing(
    session: Session, sessions: sessionmaker[Session]
) -> None:
    recipe = _cookidoo_recipe(session, "r1", "Rezept r1")
    session.commit()
    pages = FakeCalendar()
    _steps(pages, "r1")

    report = fill_steps(sessions, pages, dry_run=True)

    assert [candidate.source_id for candidate in report.candidates] == ["r1"]
    assert pages.step_requests == [] and report.filled == []
    session.expire_all()
    assert recipe.instructions is None


def test_limit_and_throttle(
    session: Session, sessions: sessionmaker[Session], no_waiting: list[float]
) -> None:
    for rid in ("r1", "r2", "r3"):
        _cookidoo_recipe(session, rid, f"Rezept {rid}")
    session.commit()
    pages = FakeCalendar()
    for rid in ("r1", "r2", "r3"):
        _steps(pages, rid)

    report = fill_steps(sessions, pages, limit=2)

    assert pages.step_requests == ["r1", "r2"]
    assert len(report.filled) == 2
    assert no_waiting == [fetch_cookidoo_steps.STEP_DELAY_SECONDS]


def test_wrong_title_missing_and_empty_steps_are_reported(
    session: Session, sessions: sessionmaker[Session]
) -> None:
    renamed = _cookidoo_recipe(session, "r1", "Von Hand umbenannt")
    _cookidoo_recipe(session, "r2", "Rezept r2")
    _cookidoo_recipe(session, "r3", "Rezept r3")
    session.commit()
    pages = FakeCalendar()
    _steps(pages, "r1")
    pages.steps["r3"] = []

    report = fill_steps(sessions, pages)

    assert report.filled == []
    assert [c.title for c in report.without_steps] == ["Rezept r3"]
    assert [c.title for c, _ in report.skipped] == ["Von Hand umbenannt", "Rezept r2"]
    assert "Rezept r1" in report.skipped[0][1]
    session.expire_all()
    assert renamed.instructions is None


def test_outage_aborts_and_keeps_progress(
    monkeypatch: pytest.MonkeyPatch, session: Session, sessions: sessionmaker[Session]
) -> None:
    monkeypatch.setattr(fetch_cookidoo_steps, "BATCH_SIZE", 1)
    first = _cookidoo_recipe(session, "r1", "Rezept r1")
    second = _cookidoo_recipe(session, "r2", "Rezept r2")
    session.commit()
    pages = FakeCalendar()
    _steps(pages, "r1")
    _steps(pages, "r2")
    original = pages.recipe_steps

    def fail_on_second(recipe_id: str) -> RecipeSteps:
        if recipe_id == "r2":
            pages.steps_unreachable = True
        return original(recipe_id)

    monkeypatch.setattr(pages, "recipe_steps", fail_on_second)

    report = fill_steps(sessions, pages)

    assert report.aborted is not None
    assert [c.title for c in report.filled] == ["Rezept r1"]
    session.expire_all()
    assert first.instructions is not None and second.instructions is None


def test_second_run_has_nothing_left(session: Session, sessions: sessionmaker[Session]) -> None:
    _cookidoo_recipe(session, "r1", "Rezept r1")
    session.commit()
    pages = FakeCalendar()
    _steps(pages, "r1")
    fill_steps(sessions, pages)

    report = fill_steps(sessions, pages)

    assert report.candidates == [] and pages.step_requests == ["r1"]


def test_without_connection_the_script_stops(
    monkeypatch: pytest.MonkeyPatch, migrated: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fetch_cookidoo_steps, "get_settings", lambda: migrated)
    monkeypatch.setattr("sys.argv", ["fetch_cookidoo_steps"])

    assert fetch_cookidoo_steps.main() == fetch_cookidoo_steps.EXIT_NOT_CONNECTED
    assert "nicht verbunden" in capsys.readouterr().out


def test_dry_run_works_without_connection(
    monkeypatch: pytest.MonkeyPatch, migrated: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fetch_cookidoo_steps, "get_settings", lambda: migrated)
    monkeypatch.setattr("sys.argv", ["fetch_cookidoo_steps", "--dry-run"])

    assert fetch_cookidoo_steps.main() == 0
    assert capsys.readouterr().out.splitlines()[-2] == "0 Cookidoo-Rezepte ohne Kochschritte."


def test_report_names_every_filled_recipe_and_ends_with_the_count(
    monkeypatch: pytest.MonkeyPatch,
    session: Session,
    migrated: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _cookidoo_recipe(session, "r1", "Rezept r1")
    _cookidoo_recipe(session, "r2", "Von Hand umbenannt")
    session.commit()
    pages = FakeCalendar()
    _steps(pages, "r1")
    _steps(pages, "r2")
    monkeypatch.setattr(fetch_cookidoo_steps, "get_settings", lambda: migrated)
    monkeypatch.setattr(fetch_cookidoo_steps, "CookidooAccount", lambda *_: _Connected(pages))
    monkeypatch.setattr("sys.argv", ["fetch_cookidoo_steps"])

    assert fetch_cookidoo_steps.main() == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "Gefüllt:" and "r1" in lines[1] and "Rezept r1" in lines[1]
    assert "Von Hand umbenannt: Titel passt nicht" in lines[3]
    assert lines[-1].startswith("2 ohne Kochschritte gefunden. Gefüllt: 1,")


def test_dry_run_ends_with_the_count(
    monkeypatch: pytest.MonkeyPatch,
    session: Session,
    migrated: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _cookidoo_recipe(session, "r1", "Rezept r1")
    session.commit()
    monkeypatch.setattr(fetch_cookidoo_steps, "get_settings", lambda: migrated)
    monkeypatch.setattr("sys.argv", ["fetch_cookidoo_steps", "--dry-run", "--limit", "5"])

    assert fetch_cookidoo_steps.main() == 0

    lines = capsys.readouterr().out.splitlines()
    assert "r1" in lines[1] and "Rezept r1" in lines[1]
    assert lines[-2:] == [
        "1 Cookidoo-Rezepte ohne Kochschritte.",
        "Ohne --dry-run würden 1 abgefragt (ca. 1 s).",
    ]


class _Connected:
    """Verbundener Zugang aus Sicht des Skripts, Schritte aus der Attrappe."""

    def __init__(self, pages: FakeCalendar) -> None:
        self._pages = pages

    def username(self) -> str:
        return "Fabi"

    def recipe_steps(self, recipe_id: str) -> RecipeSteps:
        return self._pages.recipe_steps(recipe_id)
