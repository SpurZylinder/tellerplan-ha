"""Web-Oberfläche: serverseitig gerenderte Seiten für Ingress und Vollbild-App."""

from fastapi import APIRouter, Depends

from web.access import require_login, require_user
from web.pages import (
    foods,
    icons,
    imports,
    inventory,
    inventory_admin,
    inventory_edit,
    login,
    matching,
    plan,
    recipe_link,
    recipes,
    settings_page,
    shopping,
    today,
)

router = APIRouter(include_in_schema=False)
router.include_router(login.router)
# App-Symbole unter festen Adressen, ohne Anmeldung (wie /static)
router.include_router(icons.router)

# Alle übrigen Seiten: auf dem Port der Vollbild-App nur mit Anmeldung über Home Assistant,
# überall nur für freigegebene Benutzer; Verwalter-Seiten prüfen zusätzlich require_admin
protected_pages = APIRouter(dependencies=[Depends(require_login), Depends(require_user)])
for page in (
    today,
    shopping,
    plan,
    matching,
    # vor `recipes`: /recipes/{recipe_id} finge /recipes/from-link sonst ab
    recipe_link,
    recipes,
    foods,
    imports,
    inventory,
    inventory_edit,
    inventory_admin,
    settings_page,
):
    protected_pages.include_router(page.router)
router.include_router(protected_pages)
