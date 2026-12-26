"""Rezepte anlegen und pflegen; Nährwerte pro Portion über `nutrition`.

Welches Lebensmittel eine Zeile rechnet: das bewusst gewählte Produkt der Zeile,
sonst das Standardprodukt ihrer Grundzutat (`resolved_food`). Grundzutaten
„ohne Nährwerte“ (Gewürze) zählen als vollständig mit 0 kcal.

Kochschritte stehen als Text in `recipe.instructions`, ein Schritt pro Zeile. Eine Zeile
mit `SECTION_PREFIX` davor ist eine Abschnittsüberschrift (z. B. „## Reis“), kein Schritt.

Kuchen lassen sich auf eine andere Springform umrechnen (`rescale_springform`): Mengen und
Standardportionen wachsen mit der Fläche, die Nährwerte pro Portion bleiben gleich.
"""

import enum
from dataclasses import asdict, dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import QueryableAttribute, Session, selectinload
from sqlalchemy.orm.strategy_options import _AbstractLoad

from modules.foods.models import Food
from modules.foods.service import get_food, short_name
from modules.foods.units import COUNT_UNIT, canonical_unit
from modules.nutrition.service import (
    Nutrients,
    StandardUnit,
    nutrients_for,
    to_grams,
    total_nutrients,
    uses_standard_unit,
)
from modules.recipes.models import (
    COOKIDOO_SOURCE,
    BaseIngredient,
    Recipe,
    RecipeIngredient,
    RecipeReference,
)


@dataclass(frozen=True)
class RecipeInput:
    title: str
    servings: float
    category: str | None = None
    source_url: str | None = None
    note: str | None = None
    instructions: str | None = None
    springform_cm: int | None = None


# Vorsilbe einer Abschnittsüberschrift in den Kochschritten, z. B. „## Reis“
SECTION_PREFIX = "## "


@dataclass(frozen=True)
class InstructionLine:
    """Eine Zeile der Kochschritte: ein Schritt oder eine Abschnittsüberschrift."""

    text: str
    is_section: bool = False


@dataclass(frozen=True)
class IngredientInput:
    food_id: int | None
    quantity: float | None
    unit: str | None
    is_optional: bool = False


@dataclass(frozen=True)
class MatchStatus:
    """Wie viele Pflichtzutaten ein Lebensmittel und eine Grammzahl haben."""

    matched: int
    total: int
    # Rezept ganz ohne Zutatenzeilen (z. B. Platzhalter): Nährwerte unbekannt
    empty: bool = False

    @property
    def complete(self) -> bool:
        """Alle Pflichtzutaten zugeordnet; ein Rezept ohne jede Zutat ist nie vollständig.

        Nur „nach Bedarf“ (Salz, Pfeffer) ist dagegen vollständig: 0 von 0 Pflichtzutaten.
        """
        return not self.empty and self.matched == self.total


class IngredientIssue(enum.StrEnum):
    """Warum eine Zutat nicht in die Nährwerte eingeht."""

    NO_FOOD = "no_food"
    UNKNOWN_UNIT = "unknown_unit"


@dataclass(frozen=True)
class RecipeSummary:
    recipe: Recipe
    per_serving: Nutrients
    match: MatchStatus
    issues: dict[int, IngredientIssue]


def _ingredient_loads(ingredients: _AbstractLoad) -> list[_AbstractLoad]:
    """Lädt zu jeder Zeile Produkt und Grundzutat samt Standardprodukt und Einheiten."""
    return [
        ingredients.selectinload(RecipeIngredient.food).selectinload(Food.units),
        ingredients.selectinload(RecipeIngredient.base_ingredient)
        .selectinload(BaseIngredient.default_food)
        .selectinload(Food.units),
    ]


def _with_ingredients() -> list[_AbstractLoad]:
    return _ingredient_loads(selectinload(Recipe.ingredients))


def load_recipe_details(relationship: QueryableAttribute[Recipe]) -> list[_AbstractLoad]:
    """Ladeoptionen für Module, die Rezepte über eine Beziehung holen und summarize() nutzen."""
    return _ingredient_loads(selectinload(relationship).selectinload(Recipe.ingredients))


def create_recipe(session: Session, data: RecipeInput) -> Recipe:
    recipe = Recipe(**asdict(data))
    session.add(recipe)
    session.flush()
    return recipe


def update_recipe(session: Session, recipe: Recipe, data: RecipeInput) -> Recipe:
    """Felder aus `data` übernehmen.

    Eine von Hand geänderte Springform gilt als die Form, zu der die Mengen passen;
    der Hinweis auf eine frühere Umrechnung entfällt dann.
    """
    if data.springform_cm != recipe.springform_cm:
        recipe.springform_source_cm = None
    for key, value in asdict(data).items():
        setattr(recipe, key, value)
    session.flush()
    return recipe


def delete_recipe(session: Session, recipe: Recipe) -> None:
    session.delete(recipe)
    session.flush()


def create_placeholder(session: Session, cookidoo_id: str, title: str, url: str) -> Recipe:
    """Rezept aus dem Cookidoo-Kalender, das Tellerplan noch nicht kennt: nur Titel, ID, Link.

    Ohne Zutaten und mit 1 Portion bis zur Pflege; ein späterer Import der Sammlung
    ergänzt die Zutaten (Regel 2: Titel, Link und ID, keine Nährwerte).
    """
    recipe = create_recipe(session, RecipeInput(title=title, servings=1, source_url=url))
    recipe.source = COOKIDOO_SOURCE
    recipe.source_id = cookidoo_id
    session.flush()
    return recipe


def list_placeholders(session: Session) -> list[Recipe]:
    """Rezepte aus dem Cookidoo-Kalender, die noch keine Zutaten haben (ältestes zuerst)."""
    statement = (
        select(Recipe)
        .where(Recipe.source == COOKIDOO_SOURCE, ~Recipe.ingredients.any())
        .options(*_with_ingredients())
        .order_by(Recipe.id)
    )
    return list(session.scalars(statement))


def get_recipe(session: Session, recipe_id: int) -> Recipe | None:
    return session.get(Recipe, recipe_id, options=_with_ingredients())


def list_recipes(session: Session) -> list[Recipe]:
    statement = select(Recipe).options(*_with_ingredients()).order_by(Recipe.title)
    return list(session.scalars(statement))


def list_categories(session: Session) -> list[str]:
    statement = (
        select(Recipe.category)
        .where(Recipe.category.is_not(None))
        .distinct()
        .order_by(Recipe.category)
    )
    return list(session.scalars(statement))


def toggle_favorite(session: Session, recipe: Recipe) -> Recipe:
    recipe.is_favorite = not recipe.is_favorite
    session.flush()
    return recipe


def instruction_lines(recipe: Recipe) -> list[InstructionLine]:
    """Kochschritte als Liste; leere Zeilen fallen weg, `## …` wird zur Überschrift."""
    lines = []
    for raw in (recipe.instructions or "").splitlines():
        line = raw.strip()
        if line.startswith(SECTION_PREFIX.strip()):
            title = line.lstrip("#").strip()
            if title:
                lines.append(InstructionLine(title, is_section=True))
        elif line:
            lines.append(InstructionLine(line))
    return lines


def instruction_steps(recipe: Recipe) -> list[str]:
    """Nur die Schritte, ohne Abschnittsüberschriften."""
    return [line.text for line in instruction_lines(recipe) if not line.is_section]


# Durchmesser einer Springform, die Tellerplan annimmt (cm); kleinere oder größere Werte
# sind Tippfehler oder gar keine Springform
SPRINGFORM_MIN_CM = 10
SPRINGFORM_MAX_CM = 40


@dataclass(frozen=True)
class SpringformRescale:
    """Was das Umrechnen auf eine andere Springform ändert."""

    source_cm: int
    target_cm: int
    servings_before: float

    @property
    def factor(self) -> float:
        """Verhältnis der Flächen, z. B. 26 → 28 cm ≈ 1,16."""
        return (self.target_cm / self.source_cm) ** 2

    @property
    def servings_after(self) -> float:
        return self.servings_before * self.factor


def valid_springform(value: object) -> int | None:
    """Durchmesser in cm, wenn er als Springform taugt, sonst None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if value != int(value) or not SPRINGFORM_MIN_CM <= value <= SPRINGFORM_MAX_CM:
        return None
    return int(value)


def springform_rescale(recipe: Recipe, target_cm: int) -> SpringformRescale | None:
    """Vorschau des Umrechnens; None ohne bekannte Form, bei gleicher Größe oder Unsinn."""
    source_cm = recipe.springform_cm
    if source_cm is None or valid_springform(target_cm) is None or target_cm == source_cm:
        return None
    return SpringformRescale(source_cm, target_cm, recipe.servings)


def rescale_springform(
    session: Session, recipe: Recipe, target_cm: int
) -> SpringformRescale | None:
    """Mengen und Standardportionen dauerhaft auf eine andere Springform umrechnen.

    Faktor ist das Verhältnis der Flächen. Zeilen ohne Menge („Salz“) bleiben, der
    Originaltext der Zeile auch. Gespeichert wird genau, gerundet nur in der Anzeige.
    Plan und Tagebuch sind nicht betroffen: Ein Stück bleibt gleich groß, die Nährwerte
    pro Portion bleiben gleich.
    """
    change = springform_rescale(recipe, target_cm)
    if change is None:
        return None
    _scale(recipe, change.factor)
    if recipe.springform_source_cm is None:
        recipe.springform_source_cm = change.source_cm
    recipe.springform_cm = change.target_cm
    session.flush()
    return change


def _scale(recipe: Recipe, factor: float) -> None:
    """Mengen, Grammzahlen und Standardportionen mal `factor`; Zeilen ohne Menge bleiben."""
    for ingredient in recipe.ingredients:
        if ingredient.quantity is not None:
            ingredient.quantity *= factor
        if ingredient.grams is not None:
            ingredient.grams *= factor
    recipe.servings *= factor


def scale_to_servings(session: Session, recipe: Recipe, servings: float) -> float | None:
    """Rezept dauerhaft auf `servings` Portionen umrechnen; liefert den Faktor oder None.

    Die Nährwerte pro Portion bleiben gleich, der Originaltext der Zeilen auch.
    """
    if servings <= 0 or recipe.servings <= 0 or servings == recipe.servings:
        return None
    factor = servings / recipe.servings
    _scale(recipe, factor)
    session.flush()
    return factor


def is_rescaled(recipe: Recipe) -> bool:
    """Wurde das Rezept von der Form der Quelle auf eine andere umgerechnet?"""
    source = recipe.springform_source_cm
    return source is not None and source != recipe.springform_cm


def describe_ingredient(quantity: float | None, unit: str | None, food_name: str) -> str:
    """Zeilentext wie „200 g Skyr“."""
    parts = [
        f"{quantity:g}".replace(".", ",") if quantity is not None else "",
        unit or "",
        food_name,
    ]
    return " ".join(part for part in parts if part)


def add_ingredient(session: Session, recipe: Recipe, data: IngredientInput) -> RecipeIngredient:
    food = get_food(session, data.food_id) if data.food_id is not None else None
    unit = canonical_unit(data.unit or "") or None
    grams = to_grams(food, data.quantity, unit) if food and data.quantity is not None else None
    ingredient = RecipeIngredient(
        position=len(recipe.ingredients) + 1,
        raw_text=describe_ingredient(data.quantity, unit, food.name if food else "?"),
        name=short_name(food) if food else None,
        quantity=data.quantity,
        unit=unit,
        food=food,
        grams=grams,
        is_optional=data.is_optional,
    )
    recipe.ingredients.append(ingredient)
    session.flush()
    return ingredient


def remove_ingredient(session: Session, recipe: Recipe, ingredient_id: int) -> None:
    recipe.ingredients[:] = [i for i in recipe.ingredients if i.id != ingredient_id]
    for position, ingredient in enumerate(recipe.ingredients, start=1):
        ingredient.position = position
    session.flush()


def is_as_needed(ingredient: RecipeIngredient) -> bool:
    """Zeile ohne Menge („Salz“, „Öl zum Braten“): nach Bedarf, zählt nicht mit."""
    return ingredient.quantity is None and ingredient.grams is None


def resolved_food(ingredient: RecipeIngredient) -> Food | None:
    """Bewusst gewähltes Produkt der Zeile, sonst das Standardprodukt der Grundzutat."""
    if ingredient.food is not None:
        return ingredient.food
    base = ingredient.base_ingredient
    return base.default_food if base is not None else None


def has_no_nutrients(ingredient: RecipeIngredient) -> bool:
    """Grundzutat „ohne Nährwerte“ (z. B. Gewürz) und kein eigenes Produkt gewählt."""
    base = ingredient.base_ingredient
    return ingredient.food is None and base is not None and base.no_nutrients


def effective_grams(ingredient: RecipeIngredient) -> float | None:
    """Grammzahl einer Zeile; neu berechnet, falls inzwischen eine Einheit gepflegt wurde."""
    food = resolved_food(ingredient)
    if food is None:
        return None
    if ingredient.quantity is None:
        return ingredient.grams
    return to_grams(food, ingredient.quantity, ingredient.unit)


def ingredient_issue(ingredient: RecipeIngredient) -> IngredientIssue | None:
    if has_no_nutrients(ingredient):
        return None
    if resolved_food(ingredient) is None:
        return IngredientIssue.NO_FOOD
    if not is_as_needed(ingredient) and effective_grams(ingredient) is None:
        return IngredientIssue.UNKNOWN_UNIT
    return None


def summarize(recipe: Recipe) -> RecipeSummary:
    """Nährwerte pro Portion und Matching-Grad; optionale Zutaten und „nach Bedarf“ zählen nicht."""
    required = [i for i in recipe.ingredients if not i.is_optional and not is_as_needed(i)]
    resolved = [
        (food, grams)
        for i in required
        if (food := resolved_food(i)) is not None and (grams := effective_grams(i)) is not None
    ]
    # Je Zeile einmal zählen: Eine Grundzutat „ohne Nährwerte“ kann zugleich ein
    # Standardprodukt haben (z. B. Pfeffer) und darf dann nicht doppelt zählen.
    covered = sum(1 for i in required if ingredient_issue(i) is None)
    total = total_nutrients(resolved)
    per_serving = total.scaled(1 / recipe.servings) if recipe.servings else total
    issues = {i.id: issue for i in recipe.ingredients if (issue := ingredient_issue(i))}
    return RecipeSummary(
        recipe=recipe,
        per_serving=per_serving,
        match=MatchStatus(
            matched=covered,
            total=len(required),
            empty=not recipe.ingredients,
        ),
        issues=issues,
    )


@dataclass(frozen=True)
class LineNutrition:
    """Eine Zeile in der Aufschlüsselung: was gerechnet wird und mit wie viel."""

    ingredient: RecipeIngredient
    label: str
    food: Food | None
    chosen: bool
    grams: float | None
    # Gerechnet mit einer Standard-Einheit (z. B. 1 EL = 15 g), weil das Produkt keine eigene hat
    standard_unit: StandardUnit | None
    nutrients: Nutrients | None


# Einheiten, die bei mehr als einem anders heißen („2 Prisen“)
UNIT_PLURALS = {
    "Prise": "Prisen",
    "Dose": "Dosen",
    "Scheibe": "Scheiben",
    "Kugel": "Kugeln",
    "Packung": "Packungen",
    "Flasche": "Flaschen",
    "Tasse": "Tassen",
    "Zweig": "Zweige",
    "Blatt": "Blätter",
}


def _display_unit(quantity: float | None, unit: str | None) -> str | None:
    if unit == COUNT_UNIT:
        return None
    if unit and quantity is not None and quantity > 1:
        return UNIT_PLURALS.get(unit, unit)
    return unit


def ingredient_label(ingredient: RecipeIngredient) -> str:
    """Zeilentext fürs Rezept und zum Kochen: „200 ml Milch“ – ohne Produktnamen."""
    name = ingredient.name or ingredient.raw_text
    food = ingredient.food
    if food is not None and ingredient.base_ingredient is None and name == food.name:
        name = short_name(food)  # ältere Zeilen von Hand trugen den vollen Lebensmittelnamen
    unit = _display_unit(ingredient.quantity, ingredient.unit)
    return describe_ingredient(ingredient.quantity, unit, name)


def _standard_unit_of(ingredient: RecipeIngredient, food: Food | None) -> StandardUnit | None:
    if food is None or ingredient.quantity is None:
        return None
    return uses_standard_unit(food, ingredient.unit)


def line_breakdown(recipe: Recipe) -> list[LineNutrition]:
    """Je Zeile das gerechnete Produkt und seine Nährwerte (None, wenn nicht rechenbar)."""
    result = []
    for ingredient in recipe.ingredients:
        food = resolved_food(ingredient)
        grams = effective_grams(ingredient)
        nutrients = nutrients_for(food, grams) if food is not None and grams is not None else None
        result.append(
            LineNutrition(
                ingredient=ingredient,
                label=ingredient_label(ingredient),
                food=food,
                chosen=ingredient.food is not None and ingredient.base_ingredient is not None,
                grams=grams,
                standard_unit=_standard_unit_of(ingredient, food),
                nutrients=nutrients,
            )
        )
    return result


def get_ingredient(recipe: Recipe, ingredient_id: int) -> RecipeIngredient | None:
    return next((i for i in recipe.ingredients if i.id == ingredient_id), None)


def update_line(
    session: Session,
    ingredient: RecipeIngredient,
    name: str,
    quantity: float | None,
    unit: str | None,
    is_optional: bool,
) -> None:
    """Name, Menge und Einheit einer Zeile ändern; der Originaltext bleibt erhalten."""
    ingredient.name = name
    ingredient.quantity = quantity
    ingredient.unit = canonical_unit(unit) if unit and quantity is not None else None
    ingredient.is_optional = is_optional
    food = resolved_food(ingredient)
    has_quantity = food is not None and quantity is not None
    ingredient.grams = to_grams(food, quantity, ingredient.unit) if has_quantity else None
    session.flush()


def recipe_summaries(session: Session) -> list[RecipeSummary]:
    return [summarize(recipe) for recipe in list_recipes(session)]


# Endungen der Mehrzahl (und das -e der Einzahl), die der Schlüssel am letzten Wort weglässt:
# „Tomaten“ = „Tomate“, „Zwiebeln“ = „Zwiebel“, „Lachsfilets“ = „Lachsfilet“
PLURAL_ENDINGS = ("en", "n", "e", "s")
# So viele Buchstaben bleiben mindestens stehen („Reis“, „Eier“ und „Mais“ bleiben ganz)
MIN_STEM_LENGTH = 4


def _stem(word: str) -> str:
    for ending in PLURAL_ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= MIN_STEM_LENGTH:
            return word[: -len(ending)]
    return word


def alias_key(name: str) -> str:
    """Vergleichsschlüssel eines Zutatennamens, unabhängig von Schreibweise und Mehrzahl.

    Groß/klein, ß/ss, Bindestrich/Leerzeichen und die Mehrzahl des letzten Wortes
    zählen nicht: „Rote  Zwiebeln“ = „rote Zwiebel“, „Cheddar-Käse“ = „Cheddar Käse“.
    Ein geänderter Schlüssel braucht eine Migration (siehe 0014).
    """
    words = name.casefold().replace("-", " ").split()
    if words:
        words[-1] = _stem(words[-1])
    return " ".join(words)


def list_without_instructions(session: Session, source: str) -> list[Recipe]:
    """Rezepte einer Quelle mit Quell-ID und Zutaten, aber ohne Kochschritte (ältestes zuerst).

    Platzhalter (noch ohne Zutaten) fehlen: Sie bekommen ihre Schritte beim Füllen.
    """
    statement = (
        select(Recipe)
        .where(
            Recipe.source == source,
            Recipe.source_id.is_not(None),
            Recipe.ingredients.any(),
            # trim() ohne zweites Argument entfernt in SQLite nur Leerzeichen
            func.trim(func.coalesce(Recipe.instructions, ""), " \t\r\n") == "",
        )
        .order_by(Recipe.id)
    )
    return list(session.scalars(statement))


def find_recipe_by_source(session: Session, source: str, source_id: str) -> Recipe | None:
    statement = (
        select(Recipe)
        .where(Recipe.source == source, Recipe.source_id == source_id)
        .options(*_with_ingredients())
    )
    return session.scalar(statement)


def set_reference(session: Session, recipe: Recipe, values: dict[str, float | None]) -> None:
    """Vergleichswerte der Quelle pro Portion speichern – nur zur Anzeige, nie gerechnet."""
    recipe.reference = RecipeReference(
        kcal=values.get("kcal"),
        protein_g=values.get("protein_g"),
        fat_g=values.get("fat_g"),
        carbs_g=values.get("carbs_g"),
    )
    session.flush()
