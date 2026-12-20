"""Ausgeblendete Rezeptkategorien (Option `hidden_recipe_categories`, 0.8.0 Schritt K4)."""

import re

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from factories import make_recipe
from settings import Settings


def _with(settings: Settings, **update: object) -> Settings:
    """Einstellungen mit „Vorspeise“ in `recipe_categories` und den Änderungen in `update`."""
    categories = [*settings.recipe_categories, "Vorspeise"]
    return Settings.model_validate(
        {**settings.model_dump(), "recipe_categories": categories, **update}
    )


def _rows(page: str) -> dict[str, str]:
    """Zeilen der Rezeptliste als Titel → Attribute des <li>."""
    rows = re.findall(r'<li data-title="([^"]*)"(.*?)>', page, flags=re.DOTALL)
    return {title: attributes for title, attributes in rows}


def test_default_hides_vorspeise(settings: Settings) -> None:
    configured = _with(settings)
    without_option = configured.model_dump(exclude={"hidden_recipe_categories"})

    assert Settings.model_validate(without_option).hidden_categories == {"Vorspeise"}


def test_empty_option_hides_nothing(settings: Settings) -> None:
    configured = _with(settings, hidden_recipe_categories=[])

    assert configured.hidden_categories == set()


def test_unknown_hidden_category_is_ignored(settings: Settings) -> None:
    configured = _with(settings, hidden_recipe_categories=["Vorspeise", "Party"])

    assert configured.hidden_categories == {"Vorspeise"}


def test_hidden_category_not_in_recipe_categories_hides_nothing(settings: Settings) -> None:
    # Die Testoptionen kennen „Vorspeise“ nicht; die Vorgabe bleibt dann wirkungslos
    assert "Vorspeise" not in settings.recipe_categories
    assert settings.hidden_categories == set()


def test_recipe_list_marks_hidden_categories(
    ingress_client: TestClient, session: Session, migrated: Settings
) -> None:
    ingress_client.app.state.settings = _with(migrated)
    make_recipe(session, title="Bruschetta").category = "Vorspeise"
    make_recipe(session, title="Linsen-Dal").category = "Hauptgericht"
    make_recipe(session, title="Ohne Kategorie")
    session.commit()

    page = ingress_client.get("/recipes").text
    rows = _rows(page)

    assert "data-hidden" in rows["bruschetta"]
    assert "data-hidden" not in rows["linsen-dal"]
    assert "data-hidden" not in rows["ohne kategorie"]
    # Der Chip der Kategorie bleibt, damit man die Vorspeisen erreicht
    assert 'data-category="Vorspeise">Vorspeise</button>' in page


def test_recipe_list_without_hidden_categories_marks_nothing(
    ingress_client: TestClient, session: Session, migrated: Settings
) -> None:
    ingress_client.app.state.settings = _with(migrated, hidden_recipe_categories=[])
    make_recipe(session, title="Bruschetta").category = "Vorspeise"
    session.commit()

    assert "data-hidden" not in _rows(ingress_client.get("/recipes").text)["bruschetta"]
