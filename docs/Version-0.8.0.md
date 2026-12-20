# Version 0.8.0 – Kochschritte von Cookidoo, Rezepte von Chefkoch und Einfach Backen

Plan vom 2026-12-20. Rahmen und Regel für Befunde: [[Versionsplan]]. Aufbau wie bei [[Version-0.7.0]]: Jeder Schritt läuft für sich, hat Tests und darf als **0.7.x** erscheinen. 0.8.0 wird erst gesetzt, wenn der Test auf dem Pi vollständig abgeschlossen ist.

## Ziel

- **Kochschritte bei jedem Import:** Neue Rezepte bringen ihre Kochschritte immer mit, egal aus welcher Quelle (Cookidoo, Chefkoch, Einfach Backen, Sammlung aus `tools/cookidoo_fetch.py`).
- **Vorhandene Schritte sind tabu:** Ein Import schreibt Kochschritte nur in ein Rezept, das noch **keine** hat. Wer Rezept oder Schritte beim Kochen überarbeitet hat, behält seine Fassung.
- **Bestand einmal nachziehen:** Ein Hilfsskript geht alle Cookidoo-Rezepte durch. Bei jedem Rezept ohne Kochschritte ruft es die Rezeptseite auf und übernimmt die Schritte. Es wird per Bash in der HA-Instanz gestartet. In der Oberfläche gibt es dafür keinen Knopf.
- **Chefkoch und Einfach Backen:** Rezepte von chefkoch.de und einfachbacken.de lassen sich über ihren Link importieren, so wie Cookidoo-Rezepte: Titel, Standardportionen, Link, Quell-ID, rohe Zutatenzeilen und Kochschritte. Danach werden die Zutaten wie gewohnt zugeordnet.

Die Kochschritte kommen zuerst: Sie bauen auf dem vorhandenen Cookidoo-Abruf auf und sind schnell nutzbar. Die Chefkoch- und Einfach-Backen-Importer nutzen danach dasselbe Lesen der Schritte.

## Ausgangslage

- Kochschritte gibt es seit Migration 0004 als `recipe.instructions` (ein Schritt pro Zeile). Angezeigt werden sie nur auf der Kochen-Seite (`instruction_steps` in `modules/recipes/service.py`).
- `modules/importers/cookidoo_page.py` liest aus dem JSON-LD (`schema.org/Recipe`) nur Titel, Portionen, Gesamtzeit, Zutaten und Nährwerte zum Vergleich. `recipeInstructions` liest es noch nicht.
- Ein erneuter Import lässt Kochschritte schon heute stehen (`_with_instructions` in `modules/importers/service.py`). Das bleibt so.
- Die Rezeptseite holt `cookidoo.CookidooAccount.recipe_page`: Sie ist öffentlich, also ohne Anmeldung, gedrosselt und mit Größen- und Zeitgrenze. Das Füllen von Platzhaltern (`web/cookidoo_fill.py`) prüft vor dem Import den Titel (`same_title`).
- Am 2026-10-25 war entschieden: Kochschritte von Cookidoo werden zunächst nicht übernommen, sondern später ergänzt, und Regel 2 wird dafür erweitert ([[Architektur#Ausbaustufen und offene Punkte]]). Das geschieht jetzt.

## Entscheidungen

Punkte 1 bis 4, 8 und 9 hat Fabian am 2026-12-20 entschieden. Eine erste Fassung vom selben Tag (Knopf in den Einstellungen, vorhandene Schritte ersetzen) ist damit verworfen. Die übrigen Punkte sind Vorschläge und werden vor dem jeweiligen Schritt bestätigt.

1. **Nie überschreiben (entschieden 2026-12-20):** Ein Import, das Hilfsskript eingeschlossen, setzt Kochschritte nur, wenn `recipe.instructions` leer ist (leer oder nur Leerraum). Vorhandene Schritte bleiben immer stehen, auch wenn die Quelle andere liefert. **Grund:** Schritte werden beim Kochen überarbeitet, und diese Fassung ist wertvoller als die der Quelle.
2. **Kein Knopf, nur ein Hilfsskript (entschieden 2026-12-20):** `scripts/fetch_cookidoo_steps.py` wird per Bash in der HA-Instanz gestartet. Ein Knopf würde verwirren, weil die Aktion nur einmal für den Bestand gebraucht wird.
3. **Was das Skript macht (entschieden 2026-12-20):** Es nimmt alle Rezepte mit Quelle `cookidoo` und `source_id`. Ist ein Rezept ohne Kochschritte, ruft es die Rezeptseite auf, liest die Schritte und schreibt nur diese. Rezepte mit Schritten fasst es nicht an und ruft für sie auch keine Seite ab.
4. **Neue Imports bringen Schritte mit (entschieden 2026-12-20):** Regel 2 wird erweitert: Ein Import liefert Titel, Standardportionen, Quell-Link, Quell-ID, rohe Zutatenzeilen **und Kochschritte**, aber nie Nährwerte. Das gilt für jede Quelle.
5. **Nur die Schritte:** Das Skript nutzt eine eigene Funktion `fill_missing_instructions` in `modules/importers/service.py`, nicht `import_document`. So bleiben Titel, Portionen, Notiz, Kategorie, Zutaten und Vergleichswerte unberührt. Nährwerte, Plan und Tagebuch sind nicht betroffen, denn Schritte fließen nicht in die Rechnung ein (Regeln 1, 3 und 4).
6. **Titelprüfung wie beim Füllen:** Passt der Titel der Seite nicht zum Rezept, überspringt das Skript das Rezept und gibt den Grund aus.
7. **Format der Schritte:** Ein Schritt pro Zeile, wie bisher. Zeilenumbrüche innerhalb eines Schritts werden zu Leerzeichen. Bei `HowToSection` (Abschnitte, z. B. „Teig“, „Füllung“) wird der Abschnittsname als eigene Zeile vorangestellt (z. B. „Teig:“). Es gibt keine Schemaänderung.
8. **Keine Sicherung im Skript (entschieden 2026-12-20):** Die HA-Sicherung, die vor dem Lauf von Hand angelegt wird, reicht.
9. **Kategorie aus der Seite (entschieden 2026-12-20):**
   - **Einfach Backen** ist immer „Dessert“.
   - **Chefkoch** hat zwei Eigenschaften: „Mahlzeit“ (Hauptspeise, Vorspeise, Beilage, Dessert, Snack, Frühstück …) und eine Rezeptkategorie (z. B. Salat, Getränke, Shake). Beide werden aus der Seite gelesen und in dieser Reihenfolge geprüft, die erste passende Regel gilt:
     1. Rezeptkategorie „Getränke“ oder „Shake“ → „Getränk“.
     2. Mahlzeit „Beilage“ und Rezeptkategorie „Salat“ → „Salat“.
     3. Sonst die Mahlzeit, übersetzt mit einer festen Tabelle im Importer: Hauptspeise → Hauptgericht, Vorspeise → Vorspeise, Beilage → Beilage, Dessert → Dessert, Snack → Snack, Frühstück → Frühstück. Das Muster gibt es schon als `CATEGORY_NAMES` in `modules/importers/service.py`.
   - **Neue Kategorie „Vorspeise“** in `recipe_categories` (Vorgabe in `config.yaml` und `dev/options.example.json`, Beschreibung in `DOCS.md`). Eine bestehende Installation behält ihre Optionen: Auf dem Pi trägt man „Vorspeise“ einmal von Hand in der Add-on-Konfiguration nach (oder auf der Einstellseite, falls sie die Kategorien pflegt). Gebraucht wird sie vor allem für Feiern und Gäste, gekocht wird dann nach den Kochschritten. Deshalb ist sie auf der Rezeptseite **standardmäßig ausgeblendet** (entschieden 2026-12-20): Der Chip „Alle“ zeigt alle Rezepte außer den Vorspeisen, erst der Chip „Vorspeise“ zeigt sie. Welche Kategorien unter „Alle“ fehlen, legt die neue Option `hidden_recipe_categories` fest (Regel 6, Vorgabe `["Vorspeise"]`). Einen Vorfilter je Mahlzeit in `meal_categories` bekommt „Vorspeise“ nicht, sonst stünde sie jeden Tag oben in der Liste.
   - Übernommen wird nur ein Wert, der in `recipe_categories` aus den Optionen steht. Sonst bleibt die Kategorie leer und wird beim Zuordnen gewählt.
   - Eine schon gesetzte Kategorie bleibt bei einem erneuten Import stehen, wie heute.
   - In K1 prüfen: Stehen Mahlzeit und Rezeptkategorie im JSON-LD (`recipeCategory`, `keywords`) oder nur im HTML (Tags, Brotkrumen)? Wie heißen die Werte genau (z. B. „Getränke“ oder „Getränk“)?

## Schritte

### K1: Recherche (vor 0.7.1)

- [ ] Eine echte Cookidoo-Rezeptseite prüfen: In welcher Form kommt `recipeInstructions`? Möglich sind eine Liste von `HowToStep` mit `text`, `HowToSection` mit `itemListElement` oder ein einfacher Text. Wie stehen Thermomix-Angaben im Text (z. B. „10 Sek./Stufe 5“, Symbole, HTML-Entitäten)? Eine gekürzte Seite als Testdatei ablegen, wie in `test_cookidoo_page.py`.
- [ ] Dasselbe für chefkoch.de und einfachbacken.de: Gibt es JSON-LD mit `recipeIngredient`, `recipeYield` und `recipeInstructions`? Wie sehen Links und IDs aus? Was sagen die Nutzungsbedingungen zum Abruf einzelner Rezepte für den eigenen Gebrauch? Das Ergebnis kommt in diese Notiz, bevor C1 beginnt.
- [ ] Prüfen, wie man im Add-on-Container eine Shell bekommt: Wie heißt der Container (`addon_<repo-hash>_tellerplan`)? Geht `docker exec` aus dem SSH-Add-on, und muss dafür der Schutzmodus aus sein? Das Ergebnis kommt in `DOCS.md`.

### K2: Kochschritte aus der Seite lesen und beim Import mitnehmen (0.7.1)

- [ ] `cookidoo_page.py`: Eine Funktion `_instructions(data)` macht aus `recipeInstructions` eine Liste von Schritten. Sie versteht `HowToStep`, `HowToSection` (Entscheidung 7), einfachen Text und eine Liste von Texten. Texte werden gesäubert (`html.unescape`, Leerraum). Die Grenzen sind `MAX_STEP_LENGTH` (deutlich über `MAX_TEXT_LENGTH`, Schritte sind länger als Zutatenzeilen) und `MAX_STEPS`. Die Seite gilt weiter als nicht vertrauenswürdig.
- [ ] `draft_from_page` liefert `instructions` (Liste) im Entwurf. Das Format „tellerplan-recipes“ bekommt das optionale Feld `instructions`. `FORMAT_VERSION` bleibt 1, weil ältere Dateien ohne das Feld gültig bleiben.
- [ ] `import_document`: Neue Rezepte bekommen die Schritte. Bei vorhandenen Rezepten, gefüllte Platzhalter eingeschlossen, setzt `_with_instructions` die Schritte des Entwurfs nur, wenn das Rezept noch keine hat (Entscheidung 1).
- [ ] Regel 2 in `CLAUDE.md` und [[Architektur]] erweitern (Entscheidung 4).
- [ ] Tests: Schritte als `HowToStep`, als `HowToSection`, als Text und gar nicht vorhanden; HTML-Entitäten; Grenzen für Länge und Anzahl; neues Rezept mit Schritten; Platzhalter füllen bringt Schritte mit; erneuter Import mit anderen Schritten lässt vorhandene Schritte unverändert; erneuter Import füllt leere Schritte.

### K3: Hilfsskript für den Bestand (0.7.2)

- [ ] `modules/importers/service.py`: `fill_missing_instructions(session, source, drafts)` schreibt nur `recipe.instructions` und nur, wenn sie leer sind (Entscheidungen 1 und 5). Sie gibt zurück, wie viele Rezepte gefüllt wurden, welche schon Schritte hatten und welche auf der Seite keine Schritte haben.
- [ ] `scripts/fetch_cookidoo_steps.py` (wie `scripts/import_inventory.py`): Es liest `settings` wie die App (`TELLERPLAN_OPTIONS`, im Add-on `/data/options.json`) und wählt die Cookidoo-Rezepte mit leeren Schritten aus. Die Seiten holt es nacheinander über `cookidoo.CookidooAccount.recipe_page`, gedrosselt auf 1 Seite/s, mit Titelprüfung (Entscheidung 6). Es schreibt in kleinen Blöcken fest, damit die laufende App nicht lange gesperrt ist und ein Abbruch den Fortschritt behält. Ist Cookidoo nicht erreichbar, bricht es ab. Am Ende steht eine Zusammenfassung auf der Konsole (gefüllt, ohne Schritte auf der Seite, übersprungen mit Grund).
- [ ] Optionen des Skripts: `--dry-run` zeigt nur, welche Rezepte betroffen wären, ohne Abruf; `--limit N` begrenzt die Zahl der Seiten für einen ersten Probelauf.
- [ ] Mehrfach ausführbar: Ein zweiter Lauf findet nur noch Rezepte, die beim ersten leer geblieben sind.
- Keine eigene Sicherung im Skript (entschieden 2026-12-20): Vor dem Lauf wird von Hand eine HA-Sicherung angelegt, das genügt.
- [ ] Tests mit einer Attrappe für `recipe_page`: Nur leere Rezepte werden abgerufen und gefüllt. Rezepte mit Schritten bleiben byte-gleich, ohne Abruf. Alle anderen Felder bleiben unverändert (Titel, Portionen, Zutaten, Kategorie, Notiz, Vergleichswerte, Tagebuch-Snapshot). Rezepte anderer Quellen werden nicht angefasst. Ein falscher Titel wird übersprungen. Eine Seite ohne Schritte lässt das Rezept leer. Ein Abbruch bei `CookidooError` behält den Fortschritt. `--dry-run` schreibt nichts. Ein zweiter Lauf ändert nichts mehr. Die Netzsperre in den Tests bleibt aktiv.

### K4: Kategorie „Vorspeise“, auf der Rezeptseite ausgeblendet (0.7.2)

- [ ] „Vorspeise“ in die Vorgabe von `recipe_categories` aufnehmen (`config.yaml`, `dev/options.example.json`, `DOCS.md`). `test_config_consistency.py` muss weiter grün sein.
- [ ] Neue Option `hidden_recipe_categories` (Liste, Vorgabe `["Vorspeise"]`) in `settings.py`, `config.yaml`, `dev/options.example.json` und `DOCS.md`. Nur Werte aus `recipe_categories` gelten, andere werden ignoriert.
- [ ] Rezeptseite (`recipes/list.html`, `ranking.js`): Unter „Alle“ fehlen die ausgeblendeten Kategorien. Der Chip der Kategorie zeigt sie, „★ Favoriten“ zeigt Favoriten ohne die ausgeblendeten Kategorien. Ohne JavaScript bleibt die Liste vollständig.
- [ ] Prüfen, ob die Rezeptauswahl im Plan und beim Eintragen (`picker.js`) dieselbe Regel braucht. Vorschlag: Dort bleibt die Suche vollständig, damit man eine Vorspeise für eine Feier auch ohne Umweg einplanen kann.
- [ ] Tests: Die Seite gibt die ausgeblendeten Kategorien an `ranking.js` weiter (z. B. als `data-hidden`), eine leere Option blendet nichts aus, ein unbekannter Wert wird ignoriert.
- [ ] Prüfen, ob eine neue Kategorie irgendwo im Code oder in Migration 0013 als feste Liste steckt.
- [ ] Auf dem Pi „Vorspeise“ in `recipe_categories` der Add-on-Konfiguration ergänzen; `hidden_recipe_categories` kommt mit der Vorgabe (siehe Test auf dem Pi).

### C1: Importer Chefkoch (0.7.3)

- [ ] Das Lesen des JSON-LD (`recipe_data`, `clean_text`, `_servings`, `_duration`, `_instructions`, `_reference`) wandert aus `cookidoo_page.py` in ein gemeinsames `modules/importers/schema_recipe.py`. `cookidoo_page.py` nutzt es danach ebenfalls.
- [ ] `modules/importers/chefkoch_page.py`: reine Logik, Seite → Entwurf mit Kochschritten, Quelle `chefkoch`. Die Quell-ID und der geprüfte Link entstehen aus dem eingegebenen Link (Muster aus K1), nicht aus der Seite.
- [ ] Abruf außerhalb des Fachmoduls (z. B. `recipe_sites.py` neben `cookidoo.py`), nach dem Muster von `CookidooAccount._fetch_page`: `aiohttp`, `GET` ohne Anmeldung, keine Weiterleitungen, Zeitgrenze, höchstens 2 MiB, nur Status 200. Erlaubt ist nur `https://www.chefkoch.de/rezepte/…`. Den allgemeinen Teil teilen sich Cookidoo und die neuen Quellen.
- [ ] Kategorie aus Mahlzeit und Rezeptkategorie der Seite, mit den Regeln aus Entscheidung 9. Tests für jede Regel, für die Reihenfolge (ein Salat als Beilage wird „Salat“, nicht „Beilage“) und für einen Wert, der nicht in den Optionen steht.
- [ ] Unterschiede im Zeilenformat fängt der Zeilenparser ab, nicht der Importer.
- [ ] Tests mit einer gekürzten Testseite: Entwurf mit Schritten, fremde Links abgelehnt, Nährwerte nur in `reference`, ein erneuter Import legt nichts doppelt an und überschreibt keine Schritte.

### C2: Importer Einfach Backen (0.7.4)

- [ ] Wie C1 mit `einfachbacken_page.py`, Quelle `einfachbacken` und nur Links von `einfachbacken.de`. Kategorie immer „Dessert“ (Entscheidung 9).
- [ ] Tests wie bei C1.

### C3: Import per Link in der Oberfläche (0.7.5)

- [ ] Auf der Rezeptliste gibt es „Rezept aus Link importieren“: Link einfügen, die Quelle wird am Host erkannt (Cookidoo, Chefkoch, Einfach Backen), sonst kommt eine verständliche Meldung. Danach geht es direkt zur Zuordnen-Seite des neuen Rezepts.
- [ ] Ein Link, der schon importiert ist, öffnet das vorhandene Rezept (gleiche Quelle und Quell-ID) und legt nichts neu an.
- [ ] Kategorie nach Entscheidung 9, auf der Zuordnen-Seite änderbar. Cookidoo-Links ohne Kategorie, wie bisher.
- [ ] Tests: jede Quelle, ein unbekannter Host, ein doppelter Link, Rollen.

### D1: Doku (0.7.x)

- [ ] [[Architektur]]: Regel 2, Importer, Kochschritte (nur setzen, wenn leer), Quellen in der Systemübersicht. Den offenen Punkt „Kochschritte von Cookidoo“ abhaken.
- [ ] `DOCS.md`: Import per Link; Hilfsskript mit Aufruf in der HA-Instanz (Shell im Container, Befehl, `--dry-run`, `--limit`).
- [ ] `CLAUDE.md`: Regel 2, Struktur (neue Dateien unter `modules/importers` und `scripts/`) und den Befehl fürs Hilfsskript unter „Befehle“.
- [ ] [[Cookidoo-Sync]] bzw. [[Cookidoo-API-Architektur]]: Die Rezeptseite liefert jetzt auch Schritte.

## Test auf dem Pi

1. Vor dem Lauf eine HA-Sicherung anlegen.
2. In der HA-Instanz eine Shell im Add-on-Container öffnen, dann `python -m scripts.fetch_cookidoo_steps --dry-run`: Die Liste der Rezepte ohne Schritte stimmt.
3. Probelauf mit `--limit 3`, danach der volle Lauf: Die Zusammenfassung stimmt. Stichproben auf der Kochen-Seite: Die Schritte sind vollständig und lesbar, Abschnitte und Thermomix-Angaben sind erkennbar.
4. Ein Rezept mit von Hand überarbeiteten Schritten ist danach unverändert, ebenso Zutaten und Portionen. Die Tageswerte vergangener Tage sind unverändert.
5. Ein zweiter Lauf meldet nichts mehr zu tun (außer Rezepten, deren Seite keine Schritte hat).
6. Ein neues Rezept über „⇄ Cookidoo“ in den Plan holen: Der gefüllte Platzhalter hat seine Schritte.
7. „Vorspeise“ in `recipe_categories` der Add-on-Konfiguration ergänzen und prüfen, dass `hidden_recipe_categories` sie enthält. Danach steht sie in der Auswahl der Rezeptkategorie. Auf der Rezeptseite fehlt eine Vorspeise unter „Alle“ und erscheint erst mit dem Chip „Vorspeise“.
8. Je ein Rezept von Chefkoch (Hauptspeise, Salat als Beilage, Getränk) und von Einfach Backen per Link importieren, die Kategorien prüfen, Zutaten zuordnen und auf der Kochen-Seite ansehen. Die Schritte von Hand ändern, den Link noch einmal einfügen: Es öffnet sich das vorhandene Rezept, die geänderten Schritte bleiben.

## Offene Fragen

- Soll `tools/cookidoo_fetch.py` die Schritte ebenfalls ausgeben? Das wäre nur für einen Neuimport der Sammlung nötig; den Bestand deckt das Hilfsskript ab.
- Teilen-Menü per Kurzbefehl: erst mit 0.10.0 (Zugriff von außen) nützlich, bleibt dort.

## Befunde

Neue Befunde nach dem Release von 0.7.0 kommen hierher (Regel 1 im [[Versionsplan#Regel für Befunde]]). Bisher keine.
