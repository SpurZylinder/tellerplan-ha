"""Zeilenparser an echten Zeilen aus der Cookidoo-Sammlung."""

import pytest

from modules.importers.line_parser import ParsedLine, parse_line


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("350 g Brokkoliröschen", ParsedLine(350, "g", "Brokkoliröschen", None)),
        ("½ TL Muskat", ParsedLine(0.5, "TL", "Muskat", None)),
        ("1 ½ TL Salz", ParsedLine(1.5, "TL", "Salz", None)),
        ("1/2 TL Pfeffer", ParsedLine(0.5, "TL", "Pfeffer", None)),
        ("0,5 l Milch", ParsedLine(0.5, "l", "Milch", None)),
        ("2 Prisen Salz", ParsedLine(2, "Prise", "Salz", None)),
        ("1 Pck. Backpulver", ParsedLine(1, "Packung", "Backpulver", None)),
        ("2 Zweige Rosmarin", ParsedLine(2, "Zweig", "Rosmarin", None)),
        (
            "1 geh. TL Gewürzpaste für Gemüsebrühe, selbst gemacht",
            ParsedLine(1, "TL", "Gewürzpaste für Gemüsebrühe", "geh., selbst gemacht"),
        ),
        ("100 g Schinken, gekocht", ParsedLine(100, "g", "Schinken", "gekocht")),
        (
            "2 TL Kreuzkümmel (Cumin), gemahlen",
            ParsedLine(2, "TL", "Kreuzkümmel", "Cumin, gemahlen"),
        ),
        ("1 Ei (Größe M)", ParsedLine(1, "Stück", "Ei", "Größe M")),
        ("550 - 600 g Hähnchenbrustfilets", ParsedLine(575, "g", "Hähnchenbrustfilets", None)),
        ("1 - 1 ½ TL Gewürzmischung", ParsedLine(1.25, "TL", "Gewürzmischung", None)),
        ("2 Zwiebeln", ParsedLine(2, "Stück", "Zwiebeln", None)),
        ("1 rote Paprika", ParsedLine(1, "Stück", "rote Paprika", None)),
        ("1 Knoblauchzehe", ParsedLine(1, "Stück", "Knoblauchzehe", None)),
        ("1 Lorbeerblatt, getrocknet", ParsedLine(1, "Stück", "Lorbeerblatt", "getrocknet")),
        ("70 - 100 g Joghurt 3,5 %Fett", ParsedLine(85, "g", "Joghurt 3,5 %Fett", None)),
        ("280 g Weizenmehl Type 550", ParsedLine(280, "g", "Weizenmehl Type 550", None)),
        ("Salz", ParsedLine(None, None, "Salz", None)),
        ("Öl zum Braten", ParsedLine(None, None, "Öl zum Braten", None)),
        # Weitere Schreibweisen (K9/K10, 0.5.3), z. B. aus Chefkoch oder von Hand
        ("500 gr Mehl", ParsedLine(500, "g", "Mehl", None)),
        ("3 Stk Karotten", ParsedLine(3, "Stück", "Karotten", None)),
        ("1 Pkg. Vanillezucker", ParsedLine(1, "Packung", "Vanillezucker", None)),
        ("2 Esslöffel Öl", ParsedLine(2, "EL", "Öl", None)),
        # Zeilen aus der Chefkoch-API (C1, 0.7.6)
        ("1 m.-große Zwiebel(n)", ParsedLine(1, "Stück", "Zwiebel", "m.-große")),
        ("1 große Banane(n)", ParsedLine(1, "Stück", "Banane", "große")),
        (
            "6 kleine Gewürzgurke(n), fein geschnittene",
            ParsedLine(6, "Stück", "Gewürzgurke", "kleine, fein geschnittene"),
        ),
        ("1 Ei(er), Größe M", ParsedLine(1, "Stück", "Ei", "Größe M")),
        ("2 Knoblauchzehe(n)", ParsedLine(2, "Stück", "Knoblauchzehe", None)),
        ("500 g Hokkaidokürbis(se)", ParsedLine(500, "g", "Hokkaidokürbis", None)),
        ("n. B. Salz und Pfeffer", ParsedLine(None, None, "Salz und Pfeffer", "n. B.")),
        (
            "etwas Petersilie, fein gehackte",
            ParsedLine(None, None, "Petersilie", "etwas, fein gehackte"),
        ),
        ("0,5 Liter Vollmilch", ParsedLine(0.5, "l", "Vollmilch", None)),
        # Einheit direkt an der Zahl (B9, 0.7.14)
        ("200g Brokkoli", ParsedLine(200, "g", "Brokkoli", None)),
        ("0,5l Milch", ParsedLine(0.5, "l", "Milch", None)),
        ("1/2TL Pfeffer", ParsedLine(0.5, "TL", "Pfeffer", None)),
        ("1½TL Salz", ParsedLine(1.5, "TL", "Salz", None)),
        ("550-600g Hähnchenbrust", ParsedLine(575, "g", "Hähnchenbrust", None)),
        ("2Pck. Vanillezucker", ParsedLine(2, "Packung", "Vanillezucker", None)),
        # Gemischte Brüche mit Schrägstrich (B10, 0.7.14)
        ("1 1/2 TL Salz", ParsedLine(1.5, "TL", "Salz", None)),
        ("1 - 1 1/2 TL Salz", ParsedLine(1.25, "TL", "Salz", None)),
        ("2 1/2 Zwiebeln", ParsedLine(2.5, "Stück", "Zwiebeln", None)),
    ],
)
def test_real_lines(text: str, expected: ParsedLine) -> None:
    assert parse_line(text) == expected


def test_unit_word_alone_is_a_name() -> None:
    # „1 Würfel“ ohne weiteren Namen: Würfel ist dann die Zutat, nicht die Einheit
    assert parse_line("1 Würfel") == ParsedLine(1, "Stück", "Würfel", None)


@pytest.mark.parametrize(
    "text", ["7up", "200g", "5er-Pack Eier", "0/0 Tasse Milch", "1/0 TL Salz", "1 1/0 TL Salz"]
)
def test_unclear_numbers_do_not_fail(text: str) -> None:
    # Kein Absturz bei Nenner 0 (B11); ohne bekannte Einheit und Namen dahinter wird nicht getrennt
    parsed = parse_line(text)

    assert parsed.name
    assert parsed.unit in (None, "Stück")


def test_number_stuck_to_a_word_is_no_quantity() -> None:
    assert parse_line("7up") == ParsedLine(None, None, "7up", None)
    assert parse_line("5er-Pack Eier").quantity is None


def test_key_ignores_case_and_spacing() -> None:
    assert parse_line("2  Rote   Paprika").key == "rote paprika"


@pytest.mark.parametrize("text", ["etwas", "2 große", "Kleine Tomaten"])
def test_size_and_as_needed_words_alone_stay_in_the_name(text: str) -> None:
    # Ohne weiteren Namen bzw. ohne Menge davor bleibt das Wort Teil des Namens
    assert parse_line(text).note is None


def test_plural_suffix_only_directly_after_a_word() -> None:
    # „(Cumin)“ ist eine Notiz, „(n)“ an „Zwiebel(n)“ nur die Mehrzahl
    assert parse_line("2 TL Kreuzkümmel (Cumin)").note == "Cumin"
