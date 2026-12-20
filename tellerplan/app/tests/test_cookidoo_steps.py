"""Kochschritte von Cookidoo in Text umwandeln (ohne Netzwerk).

Die Beispieltexte sind selbst geschrieben, im Format, das Cookidoo liefert (geprüft am
2026-12-20 mit sechs Rezepten, siehe docs/Version-0.8.0.md, K1).
"""

import logging

import pytest

from modules.importers import cookidoo_steps
from modules.importers.cookidoo_steps import step_text, steps_from_groups

TEIG = "\ue001"
SANFT = "\ue002"
LINKS = "\ue003"
ANDICKEN = "\ue031"


def test_tags_are_removed_also_nested_and_upper_case() -> None:
    raw = (
        "Nüsse <strong><nobr>3 Sek./Stufe 8</nobr></strong> und "
        "<NOBR><nobr>200 g Wasser</nobr></NOBR> zugeben."
    )

    assert step_text(raw) == "Nüsse 3 Sek./Stufe 8 und 200 g Wasser zugeben."


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            f"<nobr>3 Min./90°C/{LINKS}/Stufe 1.5</nobr> erwärmen.",
            "3 Min./90°C/Linkslauf/Stufe 1.5 erwärmen.",
        ),
        (
            f"<nobr>5 Min./120°C/Stufe {SANFT}</nobr> dünsten.",
            "5 Min./120°C/Sanftrührstufe dünsten.",
        ),
        (f"<nobr>Teig {TEIG}/1 Min. 30 Sek.</nobr> kneten.", "Teigstufe/1 Min. 30 Sek. kneten."),
        (f"und <strong><nobr>Andicken {ANDICKEN}/100°C</nobr></strong>.", "und Andicken/100°C."),
        (f"{ANDICKEN}/90°C rühren.", "Andicken/90°C rühren."),
        (
            f"<nobr>2 Min./95°C/{LINKS}/Stufe {SANFT}</nobr> garen.",
            "2 Min./95°C/Linkslauf/Sanftrührstufe garen.",
        ),
    ],
)
def test_thermomix_symbols_become_words(raw: str, expected: str) -> None:
    assert step_text(raw) == expected


def test_unknown_symbol_is_dropped_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        text = step_text("<nobr>1 Min./\ue0ff/Stufe 4</nobr> mixen.")

    assert text == "1 Min./Stufe 4 mixen."
    assert "U+E0FF" in caplog.text


def test_entities_and_whitespace_are_normalised() -> None:
    assert step_text("Öl&nbsp;zugeben,  dann \n Deckel &amp; Messbecher  ") == (
        "Öl zugeben, dann Deckel & Messbecher"
    )


def test_tags_in_entities_stay_text() -> None:
    assert step_text("Den Teig &lt;nicht&gt; kneten.") == "Den Teig <nicht> kneten."


def test_a_step_never_looks_like_a_section() -> None:
    assert step_text("## Kein Abschnitt") == "Kein Abschnitt"


def test_one_group_has_no_section_line() -> None:
    groups = [("", ["Zwiebel <nobr>3 Sek./Stufe 5</nobr> zerkleinern.", "Öl zugeben."])]

    assert steps_from_groups(groups) == ["Zwiebel 3 Sek./Stufe 5 zerkleinern.", "Öl zugeben."]


def test_several_groups_become_sections_in_order() -> None:
    groups = [
        ("Reis", ["Reis garen."]),
        ("Sauce", ["Joghurt verrühren.", "Abschmecken."]),
    ]

    assert steps_from_groups(groups) == [
        "## Reis",
        "Reis garen.",
        "## Sauce",
        "Joghurt verrühren.",
        "Abschmecken.",
    ]


def test_group_without_title_or_steps() -> None:
    groups = [("", ["Vorbereiten."]), ("Leer", ["  ", "<nobr></nobr>"]), ("Fertig", ["Servieren."])]

    assert steps_from_groups(groups) == ["Vorbereiten.", "## Fertig", "Servieren."]


def test_no_groups_no_lines() -> None:
    assert steps_from_groups([]) == []


def test_length_and_number_are_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cookidoo_steps, "MAX_STEPS", 3)
    groups = [("A", ["1", "2"]), ("B", ["3", "4"]), ("C", ["5"])]

    assert steps_from_groups(groups) == ["## A", "1", "2", "## B", "3"]
    assert len(step_text("x" * 5000)) == cookidoo_steps.MAX_STEP_LENGTH
