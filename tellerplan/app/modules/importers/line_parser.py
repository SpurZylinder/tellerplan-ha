"""Zeilenparser: „350 g Brokkoliröschen“ → Menge 350, Einheit g, Name Brokkoliröschen.

Erkennt Brüche (½, 1 ½, 1/2, 1 1/2), Einheiten direkt an der Zahl („200g“),
Bereiche („550 - 600 g“ → Mittelwert), Zusätze wie „geh.“ und Angaben
in Klammern oder nach einem Komma als Notiz.
Einheiten werden vereinheitlicht („Prisen“ → „Prise“, „Pck.“ → „Packung“), damit
sie zu den Einheiten am Lebensmittel passen. Eine Menge ohne Einheit („2 Zwiebeln“)
bekommt „Stück“ – nie Gramm. Zeilen ohne Menge („Salz“, „Öl zum Braten“) bleiben
ohne Menge und Einheit.

Schreibweisen von Chefkoch: Größen nach der Menge („1 m.-große Zwiebel“) und „n. B.“ oder
„etwas“ am Anfang einer Zeile ohne Menge werden zur Notiz; Mehrzahl-Endungen in Klammern
(„Zwiebel(n)“, „Ei(er)“) fallen weg.
"""

import re
from dataclasses import dataclass

from modules.foods.units import COUNT_UNIT, UNIT_SPELLINGS
from modules.recipes.service import alias_key

# Zusätze zwischen Menge und Einheit, die als Notiz erhalten bleiben
MODIFIERS = ("geh.", "gestr.", "knapp", "gut", "ca.", "etwa")
# Größen direkt nach der Menge, z. B. „1 m.-große Zwiebel“, „6 kleine Gewürzgurken“
SIZE_WORDS = (
    "m.-große",
    "m.-großer",
    "m.-großes",
    "mittelgroße",
    "mittelgroßer",
    "mittelgroßes",
    "große",
    "großer",
    "großes",
    "kleine",
    "kleiner",
    "kleines",
    "gr.",
    "kl.",
)
# Statt einer Menge am Anfang der Zeile, z. B. „n. B. Salz und Pfeffer“, „etwas Petersilie“
AS_NEEDED_PREFIXES = ("n. B.", "n.B.", "nach Belieben", "nach Bedarf", "etwas", "evtl.")
FRACTIONS = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125}

_FRACTION_CHARS = "".join(FRACTIONS)
# Bruch mit Schrägstrich, auch gemischt („1 1/2“); der Nenner ist nie 0
_SLASH_FRACTION = r"(?:\d+\s+)?\d+/0*[1-9]\d*"
_NUMBER = rf"{_SLASH_FRACTION}|\d+(?:[.,]\d+)?(?:\s*[{_FRACTION_CHARS}])?|[{_FRACTION_CHARS}]"
# Ohne Leerzeichen nach der Zahl nur vor einer bekannten Einheit mit Namen dahinter:
# „200g Brokkoli“, aber nicht „7up“ oder „5er-Pack Eier“
_UNIT_WORDS = "|".join(re.escape(unit) for unit in sorted(UNIT_SPELLINGS, key=len, reverse=True))
_QUANTITY = re.compile(
    rf"^\s*(?P<low>{_NUMBER})(?:\s*[-–]\s*(?P<high>{_NUMBER}))?"
    rf"(?:\s+|(?=(?:{_UNIT_WORDS}),?\s+\S))",
    re.IGNORECASE,
)
_PARENTHESES = re.compile(r"\s*\(([^)]*)\)")
# casefold macht aus „ß“ ein „ss“; darum auch die Liste so vergleichen
_SIZE_KEYS = {word.casefold() for word in SIZE_WORDS}
# Mehrzahl-Endung direkt am Wort: „Zwiebel(n)“, „Ei(er)“, „Hokkaidokürbis(se)“
_PLURAL_SUFFIX = re.compile(r"(?<=\w)\((?:n|en|e|er|s|se|nen)\)")
# Komma als Trenner nur mit folgendem Leerzeichen, nicht in „3,5 %“
_NOTE_COMMA = re.compile(r",(?=\s|$)")


@dataclass(frozen=True)
class ParsedLine:
    quantity: float | None
    unit: str | None
    name: str
    note: str | None

    @property
    def key(self) -> str:
        """Schlüssel zum Zuordnen und Lernen: Name klein, Leerraum vereinheitlicht."""
        return alias_key(self.name)


def _number(text: str) -> float:
    text = text.strip()
    if "/" in text:
        *whole_part, fraction_part = text.split()
        numerator, denominator = fraction_part.split("/")
        return sum(map(int, whole_part)) + int(numerator) / int(denominator)
    fraction = FRACTIONS.get(text[-1], 0.0)
    whole = text[:-1].strip() if fraction else text
    return (float(whole.replace(",", ".")) if whole else 0.0) + fraction


def _split_quantity(text: str) -> tuple[float | None, str]:
    match = _QUANTITY.match(text)
    if not match:
        return None, text.strip()
    low = _number(match.group("low"))
    high = _number(match.group("high")) if match.group("high") else low
    return (low + high) / 2, text[match.end() :]


def _take_modifiers(text: str) -> tuple[list[str], str]:
    found = []
    words = text.split()
    while words and words[0].casefold() in MODIFIERS:
        found.append(words.pop(0))
    return found, " ".join(words)


def _take_size(text: str) -> tuple[list[str], str]:
    first, _, rest = text.partition(" ")
    if first.casefold() in _SIZE_KEYS and rest:
        return [first], rest
    return [], text


def _take_as_needed(text: str) -> tuple[list[str], str]:
    for prefix in AS_NEEDED_PREFIXES:
        rest = text[len(prefix) :]
        if text.casefold().startswith(prefix.casefold()) and rest.startswith(" ") and rest.strip():
            return [prefix], rest.strip()
    return [], text


def _take_unit(text: str) -> tuple[str | None, str]:
    first, _, rest = text.partition(" ")
    unit = UNIT_SPELLINGS.get(first.casefold().rstrip(","))
    if unit is None or not rest:
        return None, text
    return unit, rest


def _split_note(text: str) -> tuple[str, list[str]]:
    notes = [note.strip() for note in _PARENTHESES.findall(text) if note.strip()]
    text = _PARENTHESES.sub("", text)
    name, *after_comma = _NOTE_COMMA.split(text, maxsplit=1)
    if after_comma and after_comma[0].strip():
        notes.append(after_comma[0].strip())
    return " ".join(name.split()), notes


def parse_line(text: str) -> ParsedLine:
    """Zerlegt eine Zutatenzeile; der Originaltext bleibt beim Aufrufer erhalten."""
    quantity, rest = _split_quantity(_PLURAL_SUFFIX.sub("", " ".join(text.split())))
    modifiers, rest = _take_modifiers(rest)
    unit = None
    if quantity is not None:
        unit, rest = _take_unit(rest)
        if unit is None:
            size, rest = _take_size(rest)
            modifiers += size
        unit = unit or COUNT_UNIT
    else:
        as_needed, rest = _take_as_needed(rest)
        modifiers += as_needed
    name, notes = _split_note(rest)
    note = ", ".join(modifiers + notes) or None
    return ParsedLine(quantity=quantity, unit=unit, name=name or text.strip(), note=note)
