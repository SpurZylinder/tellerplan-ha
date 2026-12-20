"""Kochschritte für vorhandene Cookidoo-Rezepte ohne Schritte einmal nachholen.

Aufruf im Add-on (siehe docs/Docker.md), zuerst ohne Abruf zum Ansehen:

    docker exec -it app_<hash>_tellerplan python -m scripts.fetch_cookidoo_steps --dry-run
    docker exec -it app_<hash>_tellerplan python -m scripts.fetch_cookidoo_steps --limit 3
    docker exec -it app_<hash>_tellerplan python -m scripts.fetch_cookidoo_steps

Lokal in tellerplan/app mit `TELLERPLAN_OPTIONS=../../dev/options.json`.

Nimmt alle Cookidoo-Rezepte mit Zutaten, aber ohne Kochschritte, holt die Schritte über
den verbundenen Cookidoo-Zugang (die öffentliche Seite hat keine) und schreibt **nur**
`recipe.instructions`, und nur, solange sie leer sind. Rezepte mit Schritten werden nicht
abgefragt und nie geändert. Platzhalter fehlen, sie bekommen ihre Schritte beim Füllen.

Gedrosselt auf eine Anfrage je Sekunde. Abgefragt wird ohne offene Datenbank-Sitzung;
geschrieben wird in kleinen Blöcken, damit die laufende App die Datenbank kaum gesperrt
sieht und ein Abbruch den Fortschritt behält. Mehrfach ausführbar: Ein zweiter Lauf
findet nur noch Rezepte, die beim ersten leer geblieben sind. Vorher eine HA-Sicherung
anlegen, eine eigene Sicherung macht das Skript nicht.
"""

import argparse
import logging
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from sqlalchemy.orm import Session

from cookidoo import CookidooAccount, CookidooError, RecipeSteps, RecipeStepsMissingError
from db import create_db_engine, create_session_factory
from modules.importers.cookidoo_page import same_title
from modules.importers.cookidoo_steps import steps_from_groups
from modules.importers.service import fill_missing_instructions
from modules.recipes.models import COOKIDOO_SOURCE
from modules.recipes.service import get_recipe, list_without_instructions
from settings import get_settings

STEP_DELAY_SECONDS = 1.0
BATCH_SIZE = 10
EXIT_ABORTED = 1
EXIT_NOT_CONNECTED = 2


class StepsSource(Protocol):
    """Woher die Schritte kommen; erfüllt von `cookidoo.CookidooAccount`."""

    def recipe_steps(self, recipe_id: str) -> RecipeSteps: ...


@dataclass(frozen=True)
class Candidate:
    recipe_id: int
    source_id: str
    title: str


@dataclass
class Report:
    candidates: list[Candidate] = field(default_factory=list)
    filled: list[Candidate] = field(default_factory=list)
    without_steps: list[Candidate] = field(default_factory=list)
    skipped: list[tuple[Candidate, str]] = field(default_factory=list)
    # Grund, falls der Lauf abgebrochen ist (Cookidoo nicht erreichbar)
    aborted: str | None = None


def find_candidates(session: Session) -> list[Candidate]:
    return [
        Candidate(recipe.id, recipe.source_id, recipe.title)
        for recipe in list_without_instructions(session, COOKIDOO_SOURCE)
        if recipe.source_id is not None
    ]


def fill_steps(
    sessions: Callable[[], Session],
    source: StepsSource,
    *,
    dry_run: bool = False,
    limit: int | None = None,
) -> Report:
    """Holt die Schritte und schreibt sie; mit `dry_run` nur die Liste der Kandidaten."""
    report = Report()
    with sessions() as session:
        report.candidates = find_candidates(session)
    if dry_run:
        return report
    pending: dict[Candidate, list[str]] = {}
    for number, candidate in enumerate(report.candidates[:limit]):
        if number:
            time.sleep(STEP_DELAY_SECONDS)
        try:
            steps = source.recipe_steps(candidate.source_id)
        except RecipeStepsMissingError as error:
            report.skipped.append((candidate, str(error)))
            continue
        except CookidooError as error:
            report.aborted = str(error)
            break
        if not same_title(steps.name, candidate.title):
            reason = f"Titel passt nicht, bei Cookidoo heißt es „{steps.name}“."
            report.skipped.append((candidate, reason))
            continue
        lines = steps_from_groups(steps.groups)
        if not lines:
            report.without_steps.append(candidate)
            continue
        pending[candidate] = lines
        if len(pending) >= BATCH_SIZE:
            _write(sessions, pending, report)
    _write(sessions, pending, report)
    return report


def _write(
    sessions: Callable[[], Session], pending: dict[Candidate, list[str]], report: Report
) -> None:
    """Schreibt einen Block fest und leert `pending`."""
    if not pending:
        return
    with sessions() as session:
        for candidate, lines in pending.items():
            recipe = get_recipe(session, candidate.recipe_id)
            if recipe is not None and fill_missing_instructions(recipe, lines):
                report.filled.append(candidate)
            else:
                report.skipped.append((candidate, "Hat inzwischen Schritte oder fehlt."))
        session.commit()
    pending.clear()


def _line(candidate: Candidate) -> str:
    """Eine Zeile je Rezept: ID in Tellerplan, Cookidoo-ID, Titel."""
    return f"  {candidate.recipe_id:>5}  {candidate.source_id:<8}  {candidate.title}"


def _print_report(report: Report, dry_run: bool, limit: int | None) -> None:
    """Listen zuerst, die Zählung am Ende: Sie bleibt im Terminal sichtbar."""
    count = len(report.candidates)
    if dry_run:
        print("Ohne Kochschritte (ID, Cookidoo-ID, Titel):")
        for candidate in report.candidates:
            print(_line(candidate))
        planned = min(count, limit) if limit is not None else count
        print(f"{count} Cookidoo-Rezepte ohne Kochschritte.")
        print(f"Ohne --dry-run würden {planned} abgefragt (ca. {planned} s).")
        return
    sections = (
        ("Gefüllt", report.filled),
        ("Ohne Schritte bei Cookidoo", report.without_steps),
    )
    for heading, candidates in sections:
        if candidates:
            print(f"{heading}:")
            for candidate in candidates:
                print(_line(candidate))
    if report.skipped:
        print("Übersprungen:")
        for candidate, reason in report.skipped:
            print(f"{_line(candidate)}: {reason}")
    print(
        f"{count} ohne Kochschritte gefunden. Gefüllt: {len(report.filled)}, "
        f"ohne Schritte bei Cookidoo: {len(report.without_steps)}, "
        f"übersprungen: {len(report.skipped)}."
    )
    if report.aborted:
        print(f"Abgebrochen: {report.aborted} Bisher Gefülltes ist gespeichert.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Kochschritte von Cookidoo nachholen")
    parser.add_argument("--dry-run", action="store_true", help="nur auflisten, nichts abrufen")
    parser.add_argument("--limit", type=int, help="höchstens so viele Rezepte abfragen")
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    settings = get_settings()
    account = CookidooAccount(settings.cookidoo_token_path, settings.cookidoo_locale)
    if not arguments.dry_run and account.username() is None:
        print("Cookidoo ist nicht verbunden: Einstellungen → Cookidoo → Verbinden.")
        return EXIT_NOT_CONNECTED
    engine = create_db_engine(settings)
    try:
        report = fill_steps(
            create_session_factory(engine),
            account,
            dry_run=arguments.dry_run,
            limit=arguments.limit,
        )
    finally:
        engine.dispose()
    _print_report(report, arguments.dry_run, arguments.limit)
    return EXIT_ABORTED if report.aborted else 0


if __name__ == "__main__":
    sys.exit(main())
