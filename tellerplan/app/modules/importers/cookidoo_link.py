"""Link auf ein Cookidoo-Rezept → Rezept-ID und bereinigter Link."""

import re
from typing import NamedTuple
from urllib.parse import urlsplit

# Cookidoo hat je Land eine Adresse: cookidoo.de, cookidoo.co.uk, cookidoo.international …
RECIPE_HOST = re.compile(r"(?:www\.)?(cookidoo\.(?:[a-z]{2,3}|(?:com?)\.[a-z]{2}|international))")
RECIPE_PATH = re.compile(r"/recipes/recipe/([a-z]{2,3}(?:-[A-Za-z]{2,4}){0,2})/(r\d{1,12})/?")


class CookidooLink(NamedTuple):
    recipe_id: str
    url: str


def parse_link(text: str) -> CookidooLink | None:
    """ID und Link ohne Anhängsel; None, wenn es kein Link auf ein Cookidoo-Rezept ist."""
    try:
        parts = urlsplit(text.strip())
        host = RECIPE_HOST.fullmatch(parts.hostname or "")
    except ValueError:
        return None
    path = RECIPE_PATH.fullmatch(parts.path)
    if parts.scheme not in ("https", "http") or host is None or path is None:
        return None
    locale, recipe_id = path.groups()
    return CookidooLink(recipe_id, f"https://{host.group(1)}/recipes/recipe/{locale}/{recipe_id}")
