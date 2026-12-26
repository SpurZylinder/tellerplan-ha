"""Prüfung vor dem Senden an Bring: Rezepte und Portionen bestätigen (Schritt E1)."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import clock
import web.pages.shopping as shopping_page
from factories import make_food, make_recipe
from modules.planner.models import PlanEntry
from modules.planner.service import add_entry, set_servings
from modules.recipes.service import create_placeholder
from modules.shopping.service import build_shopping_list
from supervisor import TOKEN_ENV_VAR

URL = "/plan/shopping"


class Bring:
    """Hält fest, was an Bring geschrieben wird."""

    def __init__(self) -> None:
        self.items: dict[str, str] = {}

    def call_service(
        self, domain: str, service: str, data: dict[str, Any], *_: Any, **__: Any
    ) -> None:
        assert service == "add_item"
        self.items[data["item"]] = data.get("description", "")


@pytest.fixture(autouse=True)
def bring(monkeypatch: pytest.MonkeyPatch) -> Bring:
    fake = Bring()
    monkeypatch.setenv(TOKEN_ENV_VAR, "supervisor-token")
    monkeypatch.setattr(shopping_page, "call_service", fake.call_service)
    monkeypatch.setattr(shopping_page, "call_service_with_response", lambda *_, **__: {})
    monkeypatch.setattr(shopping_page, "_start_thread", lambda work: work())
    return fake


def _entry(session: Session, title: str, food: str, days: int = 0) -> PlanEntry:
    """Rezept für 2 Portionen mit 300 g eines Lebensmittels, eingeplant ab heute."""
    recipe = make_recipe(
        session, title, servings=2, ingredients=[(make_food(session, food), 300, "g")]
    )
    entry = add_entry(session, clock.today() + timedelta(days=days), recipe)
    session.commit()
    return entry


@pytest.fixture
def pan(ingress_client: TestClient, session: Session) -> PlanEntry:
    return _entry(session, "Pfanne", "Broccoli")


@pytest.fixture
def curry(pan: PlanEntry, session: Session) -> PlanEntry:
    return _entry(session, "Curry", "Kichererbse", days=1)


def _form(*lines: tuple[PlanEntry, str, bool], action: str = "send", **extra: str) -> dict:
    return {
        "action": action,
        "listed": [str(entry.id) for entry, _, _ in lines],
        "servings": [servings for _, servings, _ in lines],
        "chosen": [str(entry.id) for entry, _, chosen in lines if chosen],
        **extra,
    }


def _checkbox(entry: PlanEntry, checked: bool) -> str:
    return f'name="chosen" value="{entry.id}"{" checked" if checked else ""}>'


def test_opening_the_page_sends_nothing(
    ingress_client: TestClient, pan: PlanEntry, bring: Bring
) -> None:
    text = ingress_client.get(URL).text

    assert "Stimmen Rezepte und Portionen?" in text
    assert _checkbox(pan, True) in text
    assert bring.items == {}


def test_changed_servings_change_plan_and_amounts(
    ingress_client: TestClient, pan: PlanEntry, bring: Bring, session: Session
) -> None:
    ingress_client.post(URL, data=_form((pan, "4", True)))

    session.refresh(pan)
    assert pan.servings == 4
    assert pan.shopping_sent_at is not None
    assert bring.items == {"Broccoli": "600 g"}


def test_recalculate_saves_servings_and_keeps_the_choice(
    ingress_client: TestClient, pan: PlanEntry, curry: PlanEntry, bring: Bring, session: Session
) -> None:
    form = _form((pan, "1,5", True), (curry, "2", False), action="recalculate")
    text = ingress_client.post(URL, data=form).text

    session.refresh(pan)
    assert pan.servings == 1.5
    assert "Broccoli (225 g)" in text
    assert "Kichererbse" not in text
    assert _checkbox(pan, True) in text
    assert _checkbox(curry, False) in text
    assert bring.items == {}


def test_skipped_recipe_stays_open(
    ingress_client: TestClient, pan: PlanEntry, curry: PlanEntry, bring: Bring, session: Session
) -> None:
    text = ingress_client.post(URL, data=_form((pan, "2", True), (curry, "2", False))).text

    session.refresh(curry)
    assert bring.items == {"Broccoli": "300 g"}
    assert curry.shopping_sent_at is None
    assert _checkbox(curry, True) in text  # steht wieder zur Auswahl


@pytest.mark.parametrize("servings", ["0", "-1", "viel", "", "nan", "inf"])
def test_invalid_servings_save_and_send_nothing(
    ingress_client: TestClient,
    pan: PlanEntry,
    curry: PlanEntry,
    bring: Bring,
    session: Session,
    servings: str,
) -> None:
    form = _form((pan, "4", True), (curry, servings, False))
    text = ingress_client.post(URL, data=form).text

    session.refresh(pan)
    assert "Curry: Portionen" in text
    assert _checkbox(curry, False) in text  # Eingaben bleiben stehen
    assert 'value="4"' in text
    assert pan.servings == 2
    assert bring.items == {}


def test_nothing_chosen_sends_nothing(
    ingress_client: TestClient, pan: PlanEntry, bring: Bring
) -> None:
    text = ingress_client.post(URL, data=_form((pan, "2", False))).text

    assert "Kein Rezept ausgewählt, nichts gesendet." in text
    assert bring.items == {}


def test_post_without_confirmation_sends_nothing(
    ingress_client: TestClient, pan: PlanEntry, bring: Bring
) -> None:
    # z. B. der alte Knopf aus einer noch offenen Planseite
    ingress_client.post(URL)

    assert bring.items == {}


def test_recipe_planned_during_the_check_stays_open(
    ingress_client: TestClient, pan: PlanEntry, curry: PlanEntry, bring: Bring, session: Session
) -> None:
    # Die Seite zeigte nur die Pfanne; das Curry kam danach in den Plan
    ingress_client.post(URL, data=_form((pan, "2", True)))

    session.refresh(curry)
    assert bring.items == {"Broccoli": "300 g"}
    assert curry.shopping_sent_at is None


def test_resend_goes_through_the_same_check(
    ingress_client: TestClient, pan: PlanEntry, curry: PlanEntry, bring: Bring
) -> None:
    ingress_client.post(URL, data=_form((pan, "2", True), (curry, "2", True)))
    bring.items.clear()

    page = ingress_client.get(URL).text
    assert f'href="{URL}?resend=true"' in page
    assert 'name="chosen"' not in page
    assert _checkbox(pan, True) in ingress_client.get(URL, params={"resend": "true"}).text

    ingress_client.post(URL, data=_form((pan, "2", False), (curry, "2", True), resend="true"))
    assert bring.items == {"Kichererbse": "300 g"}


def test_sent_recipe_is_not_sent_again_from_an_old_page(
    ingress_client: TestClient, pan: PlanEntry, bring: Bring, session: Session
) -> None:
    ingress_client.post(URL, data=_form((pan, "2", True)))
    bring.items.clear()

    ingress_client.post(URL, data=_form((pan, "6", True)))

    session.refresh(pan)
    assert bring.items == {}
    assert pan.servings == 2


def test_running_send_blocks_changes(
    monkeypatch: pytest.MonkeyPatch, ingress_client: TestClient, pan: PlanEntry, session: Session
) -> None:
    monkeypatch.setattr(shopping_page, "_start_thread", lambda work: None)
    page = ingress_client.post(URL, data=_form((pan, "2", True))).text

    ingress_client.post(URL, data=_form((pan, "5", True), action="recalculate"))

    session.refresh(pan)
    assert "Stimmen Rezepte und Portionen?" not in page
    assert pan.servings == 2


def test_placeholder_is_shown_but_never_sent(
    ingress_client: TestClient, pan: PlanEntry, bring: Bring, session: Session
) -> None:
    # B6: Als gesendet markiert, fehlten die später geladenen Zutaten in Bring
    recipe = create_placeholder(session, "r1", "Linsen-Dal", "https://cookidoo.de/r1")
    placeholder = add_entry(session, clock.today(), recipe)
    session.commit()

    text = ingress_client.get(URL).text
    assert "Linsen-Dal" in text
    assert "Zutaten fehlen noch, wird nicht gesendet" in text
    assert _checkbox(placeholder, True) not in text

    ingress_client.post(URL, data=_form((pan, "2", True), (placeholder, "1", True)))

    session.refresh(placeholder)
    assert bring.items == {"Broccoli": "300 g"}
    assert placeholder.shopping_sent_at is None


def test_unchanged_long_servings_keep_their_exact_value(
    ingress_client: TestClient, pan: PlanEntry, session: Session
) -> None:
    # nach dem Umrechnen einer Springform, angezeigt werden sechs Stellen
    exact = 12 * (28 / 26) ** 2
    set_servings(session, pan, exact)
    session.commit()

    ingress_client.post(URL, data=_form((pan, f"{exact:g}", True)))

    session.refresh(pan)
    assert pan.servings == exact


def test_list_can_be_limited_to_entries(session: Session, pan: PlanEntry, curry: PlanEntry) -> None:
    shopping = build_shopping_list(
        session, pan.day, curry.day, pantry_keywords=[], entry_ids={curry.id}
    )

    assert shopping.entries == [curry]
    assert shopping.candidates == [pan, curry]
    assert [item.name for item in shopping.items] == ["Kichererbse"]


# --- Portionen im Plan ----------------------------------------------------


def test_servings_can_be_changed_in_the_plan(
    ingress_client: TestClient, pan: PlanEntry, session: Session
) -> None:
    hint = "die Mengen dort ändern sich nicht mit"
    assert hint not in ingress_client.get("/plan").text

    text = ingress_client.post(f"/plan/entries/{pan.id}/servings", data={"servings": "3"}).text
    session.refresh(pan)
    assert pan.servings == 3
    assert "3 Portionen" in text

    ingress_client.post(URL, data=_form((pan, "3", True)))
    assert hint in ingress_client.get("/plan").text


@pytest.mark.parametrize("servings", ["0", "abc", ""])
def test_invalid_servings_in_the_plan(
    ingress_client: TestClient, pan: PlanEntry, session: Session, servings: str
) -> None:
    response = ingress_client.post(f"/plan/entries/{pan.id}/servings", data={"servings": servings})

    session.refresh(pan)
    assert "Portionen nicht geändert" in response.text
    assert pan.servings == 2


def test_set_servings_refuses_zero(session: Session, pan: PlanEntry) -> None:
    with pytest.raises(ValueError, match="größer als 0"):
        set_servings(session, pan, 0)
