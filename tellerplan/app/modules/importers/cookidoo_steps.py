"""Kochschritte von Cookidoo → Zeilen für `recipe.instructions`.

Reine Logik ohne Netzwerk: Den Abruf übernimmt `cookidoo.CookidooAccount.recipe_steps`.
Cookidoo liefert Gruppen (Abschnitte wie „Reis“, „Sauce“; bei nur einer Gruppe ohne
Titel) mit Schritten als HTML. Gefunden wurden bisher nur `<nobr>` und `<strong>`, darin
Thermomix-Angaben wie „3 Min./90°C/…/Stufe 1.5“.

Thermomix-Symbole stehen als Zeichen aus dem privaten Unicode-Bereich im Text (sie
brauchen die Schrift von Cookidoo) und werden in Wörter übersetzt; unbekannte fallen weg
und werden protokolliert, damit sie sich nachtragen lassen.

Ergebnis: ein Schritt je Zeile; bei mehreren Gruppen steht vor jeder mit Titel eine
Überschrift „## Titel“. Die Nummern der Schritte übernimmt Tellerplan nicht, die
Kochen-Seite zählt selbst. Der Text gilt als nicht vertrauenswürdig: Tags werden
entfernt, Länge und Anzahl begrenzt.
"""

import html
import logging
import re
from collections.abc import Sequence

from modules.recipes.service import SECTION_PREFIX

# Weit über jedem echten Schritt bzw. Rezept; schützt vor ausufernden Antworten
MAX_STEP_LENGTH = 2000
MAX_STEPS = 100
MAX_SECTION_LENGTH = 100
TAG_PATTERN = re.compile(r"<[^>]*>")
PRIVATE_USE_PATTERN = re.compile("[\ue000-\uf8ff]")
# Zuerst mit dem Wort davor, damit aus „Stufe ⟨Symbol⟩“ nicht „Stufe Sanftrührstufe“ wird
# Ein Modus steht als Name mit Symbol dahinter („Andicken ⟨Symbol⟩/100°C“); das Symbol fällt weg
SYMBOL_PHRASES = (
    (re.compile("Teig\\s*\ue001"), "Teigstufe"),
    (re.compile("Stufe\\s*\ue002"), "Sanftrührstufe"),
    (re.compile("Andicken\\s*\ue031"), "Andicken"),
)
# Gefunden bei Rezepten in Cookidoo (2026-12-20, siehe docs/Version-0.8.0.md, K1)
SYMBOLS = {
    "\ue001": "Teigstufe",
    "\ue002": "Sanftrührstufe",
    "\ue003": "Linkslauf",
    "\ue031": "Andicken",
}

logger = logging.getLogger(__name__)


def step_text(formatted: str, limit: int = MAX_STEP_LENGTH) -> str:
    """Ein Schritt als einfacher Text: ohne Tags, Symbole in Worten, Leerraum vereinheitlicht."""
    text = html.unescape(TAG_PATTERN.sub("", formatted))
    for pattern, word in SYMBOL_PHRASES:
        text = pattern.sub(word, text)
    for symbol, word in SYMBOLS.items():
        text = text.replace(symbol, word)
    unknown = sorted({f"U+{ord(char):04X}" for char in PRIVATE_USE_PATTERN.findall(text)})
    if unknown:
        logger.warning("Unbekannte Thermomix-Symbole entfernt: %s", ", ".join(unknown))
        # „1 Min./⟨Symbol⟩/Stufe 4“ → „1 Min./Stufe 4“
        text = re.sub(r"/\s*/", "/", PRIVATE_USE_PATTERN.sub("", text))
    # Eine Zeile mit „#“ am Anfang hielte die Kochen-Seite für eine Überschrift
    return " ".join(text.split()).lstrip("# ")[:limit]


def steps_from_groups(groups: Sequence[tuple[str, Sequence[str]]]) -> list[str]:
    """Zeilen für `recipe.instructions`, in der Reihenfolge des Rezepts."""
    with_sections = len(groups) > 1
    lines: list[str] = []
    steps = 0
    for title, formatted_steps in groups:
        section = step_text(title, MAX_SECTION_LENGTH)
        group_lines = [text for raw in formatted_steps if (text := step_text(raw))]
        group_lines = group_lines[: MAX_STEPS - steps]
        if not group_lines:
            continue
        if with_sections and section:
            lines.append(SECTION_PREFIX + section)
        lines += group_lines
        steps += len(group_lines)
    return lines
