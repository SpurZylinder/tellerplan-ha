"""Hilfen für HTML-Formulare: deutsche Zahlen lesen, Weiterleitungen."""

import math
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse

from web.templating import path_for

# Vorschläge für Einheitenfelder (datalist); umgerechnet wird über food_unit.
COMMON_UNITS = ("g", "kg", "ml", "EL", "TL", "Stück", "Prise", "Becher", "Dose", "Packung")
# Kleinste Menge und Schrittweite im Eingabefeld für Portionen
SERVINGS_STEP = 0.25


class FormError(ValueError):
    """Eingabefehler mit einer Meldung für die Oberfläche."""


def parse_number(
    value: str | None, label: str, required: bool = False, unit: str | None = None
) -> float | None:
    """Liest „1,5“ oder „1.5“; leer ergibt None (oder einen Fehler, wenn Pflicht).

    Mit `unit` darf die Einheit des Feldes dahinterstehen: „50g“, „50 g“, „2000 kcal“.
    """
    text = (value or "").strip()
    if unit:
        text = re.sub(rf"\s*{re.escape(unit)}\.?$", "", text, flags=re.IGNORECASE)
    text = text.replace(",", ".")
    if not text:
        if required:
            raise FormError(f"{label} fehlt.")
        return None
    try:
        number = float(text)
    except ValueError as error:
        example = f"50 oder 50 {unit}" if unit else "50"
        raise FormError(f"{label}: bitte eine Zahl eingeben, z. B. {example}.") from error
    if not math.isfinite(number):
        raise FormError(f"{label}: bitte eine Zahl eingeben.")
    if number < 0:
        raise FormError(f"{label} darf nicht negativ sein.")
    return number


def required_number(value: str | None, label: str, unit: str | None = None) -> float:
    number = parse_number(value, label, required=True, unit=unit)
    assert number is not None
    return number


def required_grams(value: str | None) -> float:
    """Gramm je Einheit; 0 wäre keine Angabe, sondern eine Zutat ohne Nährwerte."""
    grams = required_number(value, "Gramm", unit="g")
    if grams <= 0:
        raise FormError("Gramm müssen größer als 0 sein.")
    return grams


def required_amount(value: str | None) -> float:
    """Gegessene Menge eines Lebensmittels, größer als 0."""
    amount = required_number(value, "Menge")
    if amount <= 0:
        raise FormError("Die Menge muss größer als 0 sein.")
    return amount


def parse_servings(value: str | None, required: bool = False) -> float | None:
    """Geplante Portionen, größer als 0; leer ergibt None (oder einen Fehler, wenn Pflicht)."""
    servings = parse_number(value, "Portionen", required=required)
    if servings is not None and servings <= 0:
        raise FormError("Portionen müssen größer als 0 sein.")
    return servings


def clean_text(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


def redirect_to(
    request: Request,
    name: str,
    anchor: str = "",
    query: Mapping[str, str | list[str]] | None = None,
    **params: Any,
) -> RedirectResponse:
    """303-Weiterleitung nach einem POST (Post/Redirect/Get)."""
    url = path_for(request, name, **params)
    if query:
        url = f"{url}?{urlencode(query, doseq=True)}"
    return RedirectResponse(f"{url}{anchor}", status_code=303)
