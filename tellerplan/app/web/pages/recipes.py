"""Seiten „Rezepte“: Ranking-Liste, Detail, Anlegen/Bearbeiten, Zutaten."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from db import get_session
from modules.foods.service import get_food
from modules.planner.service import delete_entries_of_recipe
from modules.recipes.matching import (
    base_for_name,
    base_names,
    choose_product,
    create_base,
    link_name,
    set_line_base,
    set_no_nutrients,
)
from modules.recipes.models import SOURCE_LABELS, Recipe, RecipeIngredient
from modules.recipes.service import (
    SPRINGFORM_MAX_CM,
    SPRINGFORM_MIN_CM,
    IngredientInput,
    RecipeInput,
    RecipeSummary,
    SpringformRescale,
    add_ingredient,
    create_recipe,
    delete_recipe,
    get_ingredient,
    get_recipe,
    ingredient_label,
    instruction_lines,
    is_rescaled,
    line_breakdown,
    list_categories,
    recipe_summaries,
    remove_ingredient,
    rescale_springform,
    resolved_food,
    springform_rescale,
    summarize,
    toggle_favorite,
    update_line,
    update_recipe,
    valid_springform,
)
from web.access import require_admin
from web.forms import (
    COMMON_UNITS,
    FormError,
    clean_text,
    parse_number,
    redirect_to,
    required_number,
)
from web.templating import render

router = APIRouter(prefix="/recipes")
SessionDep = Annotated[Session, Depends(get_session)]


def _recipe_or_404(session: Session, recipe_id: int) -> Recipe:
    recipe = get_recipe(session, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Rezept nicht gefunden")
    return recipe


def _category_choices(request: Request, current: str | None = None) -> list[str]:
    """Kategorien aus den Einstellungen; eine ältere Kategorie des Rezepts bleibt wählbar."""
    configured = list(request.app.state.settings.recipe_categories)
    return configured if not current or current in configured else [*configured, current]


def _ordered_categories(request: Request, used: list[str]) -> list[str]:
    """Vorkommende Kategorien in der Reihenfolge der Einstellungen, unbekannte am Ende."""
    configured = request.app.state.settings.recipe_categories
    return [c for c in configured if c in used] + [c for c in used if c not in configured]


def _used_sources(summaries: list[RecipeSummary]) -> list[tuple[str, str]]:
    """Vorkommende Quellen als (Schlüssel, Anzeigename): bekannte zuerst, übrige nach Name."""
    used = {summary.recipe.source: summary.recipe.source_label for summary in summaries}
    known = [(key, label) for key, label in SOURCE_LABELS.items() if key in used]
    return known + sorted((key, label) for key, label in used.items() if key not in SOURCE_LABELS)


async def _recipe_input(
    request: Request, recipe: Recipe | None
) -> tuple[RecipeInput | None, dict[str, str], str | None]:
    form = await request.form()
    keys = ("title", "servings", "category", "source_url", "note", "instructions", "springform")
    values = {key: str(form.get(key, "")) for key in keys}
    try:
        title = clean_text(values["title"])
        if title is None:
            raise FormError("Titel fehlt.")
        category = clean_text(values["category"])
        if category and category not in _category_choices(request, recipe and recipe.category):
            raise FormError("Bitte eine Kategorie aus der Liste wählen.")
        source_url = clean_text(values["source_url"])
        if source_url and not source_url.startswith(("https://", "http://")):
            raise FormError("Der Link muss mit https:// beginnen.")
        servings = required_number(values["servings"], "Portionen")
        if servings <= 0:
            raise FormError("Portionen müssen größer als 0 sein.")
        data = RecipeInput(
            title=title,
            servings=servings,
            category=category,
            source_url=source_url,
            note=clean_text(values["note"]),
            instructions=clean_text(values["instructions"]),
            springform_cm=_springform(values["springform"]),
        )
    except FormError as error:
        return None, values, str(error)
    return data, values, None


def _springform(text: str) -> int | None:
    """Springform aus dem Formular; leer = keine."""
    value = parse_number(text, "Springform")
    if value is None:
        return None
    springform = valid_springform(value)
    if springform is None:
        raise FormError(
            f"Springform bitte als ganze Zahl von {SPRINGFORM_MIN_CM} bis {SPRINGFORM_MAX_CM} cm."
        )
    return springform


def _form_values(recipe: Recipe) -> dict[str, str]:
    return {
        "title": recipe.title,
        "servings": f"{recipe.servings:g}".replace(".", ","),
        "category": recipe.category or "",
        "source_url": recipe.source_url or "",
        "note": recipe.note or "",
        "instructions": recipe.instructions or "",
        "springform": str(recipe.springform_cm or ""),
    }


def _render_form(
    request: Request,
    recipe: Recipe | None,
    values: dict[str, str],
    error: str | None = None,
) -> HTMLResponse:
    return render(
        request,
        "recipes/form.html",
        tab="recipes",
        recipe=recipe,
        values=values,
        categories=_category_choices(request, recipe and recipe.category),
        error=error,
    )


def _render_detail(
    request: Request, recipe: Recipe, ingredient_error: str | None = None
) -> HTMLResponse:
    return render(
        request,
        "recipes/detail.html",
        tab="recipes",
        summary=summarize(recipe),
        breakdown=line_breakdown(recipe),
        units=COMMON_UNITS,
        ingredient_error=ingredient_error,
        springform_target=request.app.state.settings.default_springform_cm,
    )


@router.get("", response_class=HTMLResponse)
def recipes_page(request: Request, session: SessionDep) -> HTMLResponse:
    summaries = recipe_summaries(session)
    return render(
        request,
        "recipes/list.html",
        tab="recipes",
        summaries=summaries,
        open_lines=sum(
            1
            for summary in summaries
            for line in summary.recipe.ingredients
            if line.food is None and line.base_ingredient is None
        ),
        categories=_ordered_categories(request, list_categories(session)),
        sources=_used_sources(summaries),
        protein_weight=request.app.state.settings.ranking_protein_weight,
        hidden_categories=request.app.state.settings.hidden_categories,
    )


@router.get("/new", response_class=HTMLResponse)
def recipe_new(request: Request) -> HTMLResponse:
    return _render_form(request, None, {"servings": "2"})


@router.post("/new", response_model=None)
async def recipe_create(request: Request, session: SessionDep) -> Response:
    data, values, error = await _recipe_input(request, None)
    if data is None:
        return _render_form(request, None, values, error)
    recipe = create_recipe(session, data)
    session.commit()
    return redirect_to(request, "recipe_detail", recipe_id=recipe.id)


@router.get("/{recipe_id}", response_class=HTMLResponse)
def recipe_detail(request: Request, session: SessionDep, recipe_id: int) -> HTMLResponse:
    return _render_detail(request, _recipe_or_404(session, recipe_id))


@router.get("/{recipe_id}/cook", response_class=HTMLResponse)
def recipe_cook(request: Request, session: SessionDep, recipe_id: int) -> HTMLResponse:
    """Kochansicht: Schritte, daneben die Zutaten zum Mitlesen."""
    recipe = _recipe_or_404(session, recipe_id)
    return render(
        request,
        "recipes/cook.html",
        tab="recipes",
        recipe=recipe,
        lines=[(ingredient_label(i), i) for i in recipe.ingredients],
        steps=instruction_lines(recipe),
        rescaled=is_rescaled(recipe),
    )


def _target_cm(text: str) -> int:
    """Zielgröße aus dem Formular der Rezeptseite."""
    target = valid_springform(required_number(text, "Zielgröße"))
    if target is None:
        raise FormError(
            f"Zielgröße bitte als ganze Zahl von {SPRINGFORM_MIN_CM} bis {SPRINGFORM_MAX_CM} cm."
        )
    return target


@router.get("/{recipe_id}/springform", response_class=HTMLResponse)
def springform_preview(
    request: Request, session: SessionDep, recipe_id: int, target: str = ""
) -> HTMLResponse:
    """Bestätigung vor dem Umrechnen: Faktor, Portionen und Mengen vorher und nachher."""
    recipe = _recipe_or_404(session, recipe_id)
    if recipe.springform_cm is None:
        raise HTTPException(status_code=404, detail="Rezept hat keine Springform")
    target = target or str(request.app.state.settings.default_springform_cm)
    try:
        target_cm = _target_cm(target)
    except FormError as error:
        return _render_springform(request, recipe, target, None, str(error))
    return _render_springform(request, recipe, target, springform_rescale(recipe, target_cm))


def _render_springform(
    request: Request,
    recipe: Recipe,
    target: str,
    change: SpringformRescale | None,
    error: str | None = None,
) -> HTMLResponse:
    return render(
        request,
        "recipes/springform.html",
        tab="recipes",
        recipe=recipe,
        target=target,
        change=change,
        lines=[(ingredient_label(i), i) for i in recipe.ingredients],
        error=error,
    )


@router.post("/{recipe_id}/springform", response_model=None)
def springform_apply(
    request: Request,
    session: SessionDep,
    recipe_id: int,
    target: Annotated[str, Form()] = "",
) -> Response:
    """Rechnet Mengen und Standardportionen um; gleiche Größe ändert nichts."""
    recipe = _recipe_or_404(session, recipe_id)
    try:
        target_cm = _target_cm(target)
    except FormError as error:
        return _render_springform(request, recipe, target, None, str(error))
    rescale_springform(session, recipe, target_cm)
    session.commit()
    return redirect_to(request, "recipe_detail", recipe_id=recipe.id)


@router.get("/{recipe_id}/edit", response_class=HTMLResponse)
def recipe_edit(request: Request, session: SessionDep, recipe_id: int) -> HTMLResponse:
    recipe = _recipe_or_404(session, recipe_id)
    return _render_form(request, recipe, _form_values(recipe))


@router.post("/{recipe_id}/edit", response_model=None)
async def recipe_update(request: Request, session: SessionDep, recipe_id: int) -> Response:
    recipe = _recipe_or_404(session, recipe_id)
    data, values, error = await _recipe_input(request, recipe)
    if data is None:
        return _render_form(request, recipe, values, error)
    update_recipe(session, recipe, data)
    session.commit()
    return redirect_to(request, "recipe_detail", recipe_id=recipe.id)


@router.post("/{recipe_id}/delete", dependencies=[Depends(require_admin)])
def recipe_delete(request: Request, session: SessionDep, recipe_id: int) -> Response:
    recipe = _recipe_or_404(session, recipe_id)
    # Planeinträge über den Plan löschen, damit Cookidoo-Notizen entstehen
    delete_entries_of_recipe(session, recipe)
    delete_recipe(session, recipe)
    session.commit()
    return redirect_to(request, "recipes_page")


@router.post("/{recipe_id}/favorite", response_class=HTMLResponse)
def recipe_favorite(request: Request, session: SessionDep, recipe_id: int) -> HTMLResponse:
    """HTMX: schaltet den Favoriten-Stern um und liefert den neuen Stern."""
    recipe = toggle_favorite(session, _recipe_or_404(session, recipe_id))
    session.commit()
    return render(request, "recipes/_star.html", recipe=recipe)


@router.post("/{recipe_id}/ingredients", response_model=None)
def ingredient_add(
    request: Request,
    session: SessionDep,
    recipe_id: int,
    quantity: Annotated[str, Form()] = "",
    unit: Annotated[str, Form()] = "",
    food_id: Annotated[int | None, Form()] = None,
    is_optional: Annotated[bool, Form()] = False,
) -> Response:
    recipe = _recipe_or_404(session, recipe_id)
    try:
        if food_id is None:
            raise FormError("Bitte ein Lebensmittel auswählen.")
        amount = parse_number(quantity, "Menge")
        data = IngredientInput(
            food_id=food_id, quantity=amount, unit=clean_text(unit), is_optional=is_optional
        )
    except FormError as error:
        return _render_detail(request, recipe, ingredient_error=str(error))
    add_ingredient(session, recipe, data)
    session.commit()
    return redirect_to(request, "recipe_detail", anchor="#ingredients", recipe_id=recipe.id)


@router.post("/{recipe_id}/ingredients/{ingredient_id}/delete")
def ingredient_delete(
    request: Request, session: SessionDep, recipe_id: int, ingredient_id: int
) -> Response:
    recipe = _recipe_or_404(session, recipe_id)
    remove_ingredient(session, recipe, ingredient_id)
    session.commit()
    return redirect_to(request, "recipe_detail", anchor="#ingredients", recipe_id=recipe.id)


def _ingredient_or_404(recipe: Recipe, ingredient_id: int) -> RecipeIngredient:
    ingredient = get_ingredient(recipe, ingredient_id)
    if ingredient is None:
        raise HTTPException(status_code=404, detail="Zutat nicht gefunden")
    return ingredient


def _render_line(
    request: Request,
    session: Session,
    recipe: Recipe,
    ingredient: RecipeIngredient,
    error: str | None = None,
) -> HTMLResponse:
    return render(
        request,
        "recipes/line.html",
        tab="recipes",
        recipe=recipe,
        ingredient=ingredient,
        label=ingredient_label(ingredient),
        resolved=resolved_food(ingredient),
        base_names=base_names(session),
        units=COMMON_UNITS,
        error=error,
    )


@router.get("/{recipe_id}/ingredients/{ingredient_id}", response_class=HTMLResponse)
def ingredient_edit(
    request: Request, session: SessionDep, recipe_id: int, ingredient_id: int
) -> HTMLResponse:
    """Eine Zeile: Name, Menge, Einheit, Grundzutat und Produkt nur für dieses Rezept."""
    recipe = _recipe_or_404(session, recipe_id)
    return _render_line(request, session, recipe, _ingredient_or_404(recipe, ingredient_id))


@router.post("/{recipe_id}/ingredients/{ingredient_id}", response_model=None)
def ingredient_update(
    request: Request,
    session: SessionDep,
    recipe_id: int,
    ingredient_id: int,
    name: Annotated[str, Form()] = "",
    quantity: Annotated[str, Form()] = "",
    unit: Annotated[str, Form()] = "",
    is_optional: Annotated[bool, Form()] = False,
    base_name: Annotated[str, Form()] = "",
    food_id: Annotated[str, Form()] = "",
    no_nutrients: Annotated[bool, Form()] = False,
) -> Response:
    """Zeile speichern.

    Bekommt eine offene Zeile eine Grundzutat und ist ihr Name noch nirgends zugeordnet,
    lernt Tellerplan den Namen wie auf der Zuordnen-Seite (gilt für alle Rezepte).
    „Ohne Nährwerte“ gilt für die Grundzutat; ohne eingetragene Grundzutat heißt sie wie
    die Zeile.
    """
    recipe = _recipe_or_404(session, recipe_id)
    ingredient = _ingredient_or_404(recipe, ingredient_id)
    try:
        line_name = clean_text(name)
        if line_name is None:
            raise FormError("Der Name der Zutat fehlt.")
        amount = parse_number(quantity, "Menge")
    except FormError as error:
        return _render_line(request, session, recipe, ingredient, error=str(error))

    previous_base = ingredient.base_ingredient
    base_text = clean_text(base_name) or (line_name if no_nutrients else None)
    base = create_base(session, base_text) if base_text else None
    if base is not None:
        if previous_base is None and base_for_name(session, line_name) is None:
            link_name(session, line_name, base)
        # Der Haken zeigt den Stand der bisherigen Grundzutat; eine andere ändert nur ein Haken.
        if no_nutrients or base is previous_base:
            set_no_nutrients(session, base, no_nutrients)
    set_line_base(session, ingredient, base)
    food = get_food(session, int(food_id)) if food_id.strip().isdigit() else None
    if ingredient.base_ingredient is None and food is None:
        food = ingredient.food  # Zeile von Hand ohne Grundzutat behält ihr Lebensmittel
    choose_product(session, ingredient, food)
    update_line(session, ingredient, line_name, amount, clean_text(unit), is_optional)
    session.commit()
    return redirect_to(request, "recipe_detail", anchor="#ingredients", recipe_id=recipe.id)
