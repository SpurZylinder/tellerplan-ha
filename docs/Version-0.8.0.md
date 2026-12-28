# Version 0.8.0 – Kochschritte von Cookidoo, Rezepte von Chefkoch und Einfach Backen

Plan vom 2026-12-20. Rahmen und Regel für Befunde: [[Versionsplan]]. Aufbau wie bei [[Version-0.7.0]]: Jeder Schritt läuft für sich, hat Tests und darf als **0.7.x** erscheinen. 0.8.0 wird erst gesetzt, wenn der Test auf dem Pi vollständig abgeschlossen ist.

## Ziel

- **Kochschritte bei jedem Import:** Neue Rezepte bringen ihre Kochschritte immer mit, egal aus welcher Quelle (Cookidoo, Chefkoch, Einfach Backen, Sammlung aus `tools/cookidoo_fetch.py`).
- **Vorhandene Schritte sind tabu:** Ein Import schreibt Kochschritte nur in ein Rezept, das noch **keine** hat. Wer Rezept oder Schritte beim Kochen überarbeitet hat, behält seine Fassung.
- **Bestand einmal nachziehen:** Ein Hilfsskript geht alle Cookidoo-Rezepte durch. Bei jedem Rezept ohne Kochschritte holt es die Schritte über den verbundenen Cookidoo-Zugang (die öffentliche Seite enthält keine, siehe K1) und übernimmt sie. Es wird per Bash in der HA-Instanz gestartet. In der Oberfläche gibt es dafür keinen Knopf.
- **Chefkoch und Einfach Backen:** Rezepte von chefkoch.de und einfachbacken.de lassen sich über ihren Link importieren, so wie Cookidoo-Rezepte: Titel, Standardportionen, Link, Quell-ID, rohe Zutatenzeilen und Kochschritte. Danach werden die Zutaten wie gewohnt zugeordnet.
- **Springform:** Kuchenrezepte lassen sich auf unsere Standardform (Springform 28 cm) umrechnen. Der Import erkennt die Form der Quelle, ein Knopf am Rezept rechnet Mengen und Portionen um.
- **Prüfung vor Bring:** Bevor die Einkaufsliste an Bring geht, bestätigt man auf einer Seite, dass alle Rezepte da sind und die Portionen stimmen (neu 2026-12-26, Schritt E1). Ausgewählte Vorratsartikel wie Mehl oder Zucker kommen mit auf die Liste, wenn der Wochenplan mehr als 500 g davon braucht (Schritt E2). In Bring steht nur noch die benötigte Menge, kein Produkt (Schritt E3).

Die Kochschritte kommen zuerst: Sie bauen auf der vorhandenen Cookidoo-Anbindung auf und sind schnell nutzbar. Danach folgen die Importer für Chefkoch und Einfach Backen.

## Ausgangslage

- Kochschritte gibt es seit Migration 0004 als `recipe.instructions` (ein Schritt pro Zeile). Angezeigt werden sie nur auf der Kochen-Seite (`instruction_steps` in `modules/recipes/service.py`).
- `modules/importers/cookidoo_page.py` liest aus dem JSON-LD (`schema.org/Recipe`) nur Titel, Portionen, Gesamtzeit, Zutaten und Nährwerte zum Vergleich. `recipeInstructions` liest es noch nicht.
- Ein erneuter Import lässt Kochschritte schon heute stehen (`_with_instructions` in `modules/importers/service.py`). Das bleibt so.
- Die Rezeptseite holt `cookidoo.CookidooAccount.recipe_page`: Sie ist öffentlich, also ohne Anmeldung, gedrosselt und mit Größen- und Zeitgrenze. **Sie enthält aber keine Kochschritte** (K1). Das Füllen von Platzhaltern (`web/cookidoo_fill.py`) prüft vor dem Import den Titel (`same_title`).
- Am 2026-10-25 war entschieden: Kochschritte von Cookidoo werden zunächst nicht übernommen, sondern später ergänzt, und Regel 2 wird dafür erweitert ([[Architektur#Ausbaustufen und offene Punkte]]). Das geschieht jetzt.

## Entscheidungen

Punkte 1 bis 4 und 8 bis 12 hat Fabian am 2026-12-20 entschieden. Eine erste Fassung vom selben Tag (Knopf in den Einstellungen, vorhandene Schritte ersetzen) ist damit verworfen. Die übrigen Punkte sind Vorschläge und werden vor dem jeweiligen Schritt bestätigt.

1. **Nie überschreiben (entschieden 2026-12-20):** Ein Import, das Hilfsskript eingeschlossen, setzt Kochschritte nur, wenn `recipe.instructions` leer ist (leer oder nur Leerraum). Vorhandene Schritte bleiben immer stehen, auch wenn die Quelle andere liefert. **Grund:** Schritte werden beim Kochen überarbeitet, und diese Fassung ist wertvoller als die der Quelle.
2. **Kein Knopf, nur ein Hilfsskript (entschieden 2026-12-20):** `scripts/fetch_cookidoo_steps.py` wird per Bash in der HA-Instanz gestartet. Ein Knopf würde verwirren, weil die Aktion nur einmal für den Bestand gebraucht wird.
3. **Was das Skript macht (entschieden 2026-12-20):** Es nimmt alle Rezepte mit Quelle `cookidoo` und `source_id`. Ist ein Rezept ohne Kochschritte, holt es die Schritte von Cookidoo und schreibt nur diese. Rezepte mit Schritten fasst es nicht an und fragt für sie auch nichts ab. Nach K1 kommen die Schritte nicht von der öffentlichen Seite, sondern über die Anmeldung aus `cookidoo-api` (`get_recipe_details`). Das Skript braucht also den verbundenen Cookidoo-Zugang.
4. **Neue Imports bringen Schritte mit (entschieden 2026-12-20):** Regel 2 wird erweitert: Ein Import liefert Titel, Standardportionen, Quell-Link, Quell-ID, rohe Zutatenzeilen **und Kochschritte**, aber nie Nährwerte. Das gilt für jede Quelle.
5. **Nur die Schritte:** Das Skript nutzt eine eigene Funktion `fill_missing_instructions` in `modules/importers/service.py`, nicht `import_document`. So bleiben Titel, Portionen, Notiz, Kategorie, Zutaten und Vergleichswerte unberührt. Nährwerte, Plan und Tagebuch sind nicht betroffen, denn Schritte fließen nicht in die Rechnung ein (Regeln 1, 3 und 4).
6. **Titelprüfung wie beim Füllen:** Passt der Titel der Seite nicht zum Rezept, überspringt das Skript das Rezept und gibt den Grund aus.
7. **Format der Schritte:** Ein Schritt pro Zeile, wie bisher. Zeilenumbrüche innerhalb eines Schritts werden zu Leerzeichen. **Abschnitte** (Cookidoo-Gruppen, `HowToSection`) werden als Überschriftenzeile mit `## ` davor gespeichert, z. B. `## Reis`. Die Kochen-Seite zeigt eine solche Zeile als Zwischenüberschrift und zählt sie nicht als Schritt; die Nummerierung läuft über die Abschnitte hinweg weiter (1–11, wie bei Cookidoo). Von Hand lässt sich ein Abschnitt genauso im Rezeptformular eintragen. Hat ein Rezept nur einen Abschnitt, entfällt die Überschrift (bei Chefkoch heißt der einzige Abschnitt fast immer „Zubereitung“). Es gibt keine Schemaänderung. (Nach K1 angepasst am 2026-12-20; vorher war eine Zeile „Teig:“ geplant, die die Kochen-Seite als Schritt gezählt hätte.)
8. **Keine Sicherung im Skript (entschieden 2026-12-20):** Die HA-Sicherung, die vor dem Lauf von Hand angelegt wird, reicht.
9. **Kategorie aus der Seite (entschieden 2026-12-20):**
   - **Einfach Backen** ist immer „Dessert“.
   - **Chefkoch** hat zwei Eigenschaften: „Mahlzeit“ (Hauptspeise, Vorspeise, Beilage, Dessert, Snack, Frühstück …) und eine Rezeptkategorie (z. B. Salat, Getränke, Shake). Beide werden aus der Seite gelesen und in dieser Reihenfolge geprüft, die erste passende Regel gilt:
     1. Rezeptkategorie „Getränke“ oder „Shake“ → „Getränk“.
     2. Mahlzeit „Beilage“ und Rezeptkategorie „Salat“ → „Salat“. **Ergänzt 2026-12-22:** Der Tag „Salat“ allein genügt, auch ohne „Beilage“ (Taboulé hatte nur „Salat“). Rezepte, deren erste Mahlzeit „Vorspeise“ ist, obwohl sie bei uns Hauptgericht sind (z. B. Elsässer Flammkuchen), werden von Hand umgestellt; dafür gibt es keine Regel.
     3. Tag „Kuchen“ oder „Torte“ → „Dessert“ (entschieden 2026-12-20, nach K1: Chefkoch-Kuchen haben oft keine Mahlzeit, nur „Backen“ und „Kuchen“).
     4. Sonst die Mahlzeit, übersetzt mit einer festen Tabelle im Importer: Hauptspeise → Hauptgericht, Vorspeise → Vorspeise, Beilage → Beilage, Dessert → Dessert, Snack → Snack, Frühstück → Frühstück. Das Muster gibt es schon als `CATEGORY_NAMES` in `modules/importers/service.py`.
   - **Neue Kategorie „Vorspeise“** in `recipe_categories` (Vorgabe in `config.yaml` und `dev/options.example.json`, Beschreibung in `DOCS.md`). Eine bestehende Installation behält ihre Optionen: Auf dem Pi trägt man „Vorspeise“ einmal von Hand in der Add-on-Konfiguration nach (oder auf der Einstellseite, falls sie die Kategorien pflegt). Gebraucht wird sie vor allem für Feiern und Gäste, gekocht wird dann nach den Kochschritten. Deshalb ist sie auf der Rezeptseite **standardmäßig ausgeblendet** (entschieden 2026-12-20): Der Chip „Alle“ zeigt alle Rezepte außer den Vorspeisen, erst der Chip „Vorspeise“ zeigt sie. Welche Kategorien unter „Alle“ fehlen, legt die neue Option `hidden_recipe_categories` fest (Regel 6, Vorgabe `["Vorspeise"]`). Einen Vorfilter je Mahlzeit in `meal_categories` bekommt „Vorspeise“ nicht, sonst stünde sie jeden Tag oben in der Liste.
   - Übernommen wird nur ein Wert, der in `recipe_categories` aus den Optionen steht. Sonst bleibt die Kategorie leer und wird beim Zuordnen gewählt.
   - Eine schon gesetzte Kategorie bleibt bei einem erneuten Import stehen, wie heute.
   - In K1 prüfen: Stehen Mahlzeit und Rezeptkategorie im JSON-LD (`recipeCategory`, `keywords`) oder nur im HTML (Tags, Brotkrumen)? Wie heißen die Werte genau (z. B. „Getränke“ oder „Getränk“)?

10. **Springform umrechnen (entschieden 2026-12-20):** Unsere Standardform ist eine Springform mit 28 cm.
    - Der Import übernimmt die Zutaten **so, wie die Quelle sie angibt** (Regel 2: rohe Zeilen) und merkt sich die Springform der Quelle in der neuen Spalte `recipe.springform_cm`.
    - Am Rezept steht dann „Springform 26 cm“ mit dem Knopf **„Auf 28 cm umrechnen“**. Das Ziel ist vorgegeben durch die neue Option `default_springform_cm` (Vorgabe 28, Regel 6) und lässt sich vor dem Umrechnen ändern.
    - Umgerechnet wird über die Fläche: Faktor = (Ziel / Quelle)², z. B. 26 → 28 cm ≈ 1,16. Alle Zutatenmengen werden **dauerhaft** mit dem Faktor multipliziert (Zeilen ohne Menge wie „Salz“ bleiben). Danach gilt `springform_cm` = Ziel; ein umgerechnetes Rezept bleibt so.
    - **Die Standardportionen wachsen mit** (ein Stück bleibt gleich groß, 12 Stück werden ca. 14). Die Nährwerte pro Portion bleiben damit gleich. Planeinträge behalten ihre Portionen, das Tagebuch seine Snapshots (Regel 4).
    - Das Umrechnen gehört zu `modules/recipes` (die Zutaten gehören dem Rezept), nicht zum Import. Es geht auch bei Rezepten, deren Form man von Hand einträgt (z. B. Cookidoo oder eigene Rezepte).
    - Kochschritte werden nicht umgeschrieben (sie nennen ggf. noch „26er Springform“). Auf der Kochen-Seite steht darum ein Hinweis: „Umgerechnet auf 28 cm (Quelle: 26 cm), Backzeit prüfen.“

11. **Chefkoch Plus wird nicht importiert (entschieden 2026-12-20):** Es gibt kein Plus-Abo. Ein Rezept mit `isPlus` lehnt der Import mit dem Hinweis „Chefkoch-Plus-Rezepte werden nicht importiert“ ab, nichts wird angelegt.
13. **Chefkoch über die API (entschieden 2026-12-22):** Die inoffizielle API `api.chefkoch.de/v2/recipes/<ID>` liefert ein Rezept ohne Anmeldung als JSON, nur mit der ID: Titel, Portionen, Zutatengruppen (`amount`, `unit`, `name`, `usageInfo`), Kochschritte als Text, `fullTags`, `applianceSizes`, `isPlus`, Nährwerte und `siteUrl`. Damit entfallen das Lesen der HTML-Seite, das JSON-LD und der Devalue-Leser für `__NUXT_DATA__`. Eingabe ist ein Link oder nur die ID; der Titel im Link spielt keine Rolle (Chefkoch leitet `…/rezepte/<ID>` mit jedem Titel weiter), der Link fürs Rezept kommt aus `siteUrl`, wenn er zur ID passt, sonst wird er aus der ID gebaut. `robots.txt` der API sperrt nur Suchvorschläge und Kommentare. **Risiko:** Die API ist inoffiziell, wie `cookidoo-api`.
14. **Kochbuch als Liste (entschieden 2026-12-22):** Kochbücher gibt es bei Chefkoch nur angemeldet (`/v2/cookbooks` antwortet mit 401). Tellerplan meldet sich bei Chefkoch nicht an. Ein Kochbuch kommt darum als Liste: je Zeile ein Link oder eine ID, eingefügt unter Einstellungen → Importieren.
15. **Auf 4 Portionen hochrechnen (entschieden 2026-12-22):** Ein neues Rezept von Chefkoch (später auch Einfach Backen) mit weniger als 4 Portionen wird beim Anlegen auf 4 hochgerechnet: Mengen und Standardportionen mal 4/Portionen, die Nährwerte pro Portion bleiben gleich, der Originaltext der Zeilen auch. So muss es beim Einplanen nicht jedes Mal hochgesetzt werden. Die Zahl ist die Option `import_min_servings` (Regel 6). Die Notiz sagt „Bei Chefkoch für 2 Portionen, auf 4 hochgerechnet“, weil die Kochschritte noch die alten Mengen nennen können. **Nicht** bei Kuchen mit Springform (bei Chefkoch ist 1 Portion dort oft der ganze Kuchen; Stücke von Hand eintragen, Größe über S1 umrechnen), nicht bei Cookidoo, nicht bei vorhandenen Rezepten oder erneutem Import.
12. **Abgleich bleibt, wie er ist (entschieden 2026-12-20, nach dem Pi-Test von 0.7.1):** „⇄ Cookidoo“ holt Schritte nur für Platzhalter, nicht für schon bekannte Rezepte ohne Schritte. Den Bestand füllt einmal das Hilfsskript (K3); danach bringen neue Rezepte ihre Schritte selbst mit. Eine Erweiterung des Abgleichs wäre danach überflüssig.
16. **Prüfung vor dem Senden an Bring (entschieden 2026-12-26):** Vor dem Senden bestätigt man von Hand, dass alle Rezepte da sind und die Portionen stimmen. Portionen lassen sich dabei ändern (gilt auch im Plan), einzelne Rezepte auslassen. Einzelne Zutaten abzuhaken gehört nicht dazu, das bleibt eine Idee ([[Versionsplan#Nicht eingeplant]]). Umsetzung in E1.
17. **Vorrat ab großer Menge kaufen, nur für ausgewählte Zutaten (entschieden 2026-12-26):** Braucht der Wochenplan von einem ausgewählten Vorratsartikel (z. B. Mehl oder Zucker) zusammen **mehr als 500 g**, kommt er trotzdem auf die Einkaufsliste. Bis einschließlich 500 g bleibt er wie bisher beim Vorrat.
    - **Opt-in:** Die Regel gilt nur für Einträge der Vorratsliste (`pantry_keywords`), die in den Einstellungen ausdrücklich angehakt sind. Zu Beginn ist keiner angehakt. Wasser oder Gemüsebrühe brauchen darum keine Ausnahme (eine erste Fassung vom selben Tag galt für die ganze Vorratsliste mit Ausnahmen und ist verworfen).
    - **So umgesetzt:** Auf die Liste kommt die ganze Menge (z. B. „750 g“), nicht nur der Teil über 500 g. Gezählt werden die Rezepte, die gerade gesendet werden (die angehakten aus E1), nicht die schon gesendeten. Die Grenze ist für alle ausgewählten Zutaten dieselbe.
18. **Kein Produkt in Bring (entschieden 2026-12-26):** In den Details eines Artikels steht nur noch, was die Rezepte brauchen, z. B. „200 g“, nicht mehr „200 g · ja! Tomatenmark 200g“. Die zweite Größenangabe hat beim Einkaufen verwirrt. Damit ist der Teil von K20 aufgehoben, der das Produkt in die Details legte; der Artikel heißt weiter nach der Grundzutat. Umsetzung in E3. Standardprodukt und Packungsgröße bekommen später eine eigene Liste ([[Versionsplan#0.12.0 – REWE-Warenkorb]]).
19. **Code-Untersuchung einsortiert (entschieden 2026-12-26):** Vor 0.8.0 werden behoben: falsche Nährwerte (Q1), Zugriff über Ingress (Q2), Fotos im Keller (Q3). Nach 0.9.0 gehen B18 bis B21, weil sie nur bei einem hängenden Home Assistant, bei falschen Optionen oder in Randfällen auffallen. Offene Sitzungsfragen (B22) gehören fachlich zu K14 in 0.10.0.

## Schritte

### K1: Recherche (erledigt 2026-12-20)

Geprüft mit je einer öffentlichen Seite pro Quelle (Abruf mit dem User-Agent von Tellerplan, gedrosselt). Die Seiten liegen nur im Scratchpad, nicht im Repo.

**Cookidoo** (Rezept `r821223`):

- Die öffentliche Seite enthält **keine Kochschritte**, weder im JSON-LD (`recipeInstructions` fehlt) noch im HTML. Sichtbar sind nur Zutaten, Zeiten und Nährwerte, dazu „Kostenlos registrieren“. Die Schritte gibt es nur angemeldet.
- `cookidoo-api` 0.19.0 hat `Cookidoo.get_recipe_details(id)`. Mit Anmeldung liefert es `step_groups`: Gruppen mit `title` (darf leer sein), darin `recipe_steps` mit `title` und `formatted_text` (**HTML**, wie es die API schickt). Das ist der Weg für die Kochschritte. Tellerplan hat die Anmeldung schon (Tokens aus dem Cookidoo-Abgleich, `CookidooAccount._run`).
- Format von `formatted_text`: siehe „Test mit dem Cookidoo-Zugang“ unten.
- `recipeCategory` im JSON-LD (z. B. „Suppen“) passt nicht zu unseren Kategorien. Für Cookidoo bleibt es dabei, die Kategorie selbst zu wählen.

**Chefkoch** (Kartoffelsalat, Shake, Kartoffelpüree, Bruschetta, Tiramisu, Porridge, Kürbis-Gulasch):

- Links: `https://www.chefkoch.de/rezepte/<Zahl>/<Titel>.html`. Die Zahl ist die Quell-ID.
- Normale Rezepte haben JSON-LD mit `recipeIngredient`, `recipeYield` (`["4", "4 Portionen"]`) und `recipeInstructions` als `HowToSection` „Zubereitung“ mit `HowToStep`. Die Texte enden teils mit Leerzeichen.
- **Rezepte mit „Chefkoch Plus“** (`isPlus`, z. B. das Gulasch) haben **kein JSON-LD**. Alle Daten stehen dort nur im eingebetteten Seitenzustand `__NUXT_DATA__` (JSON im Devalue-Format: ein flaches Array, Objekte verweisen über Indizes). Das gilt auch für normale Rezepte.
- **Die Mahlzeit steht nicht sichtbar auf der Seite**, die Filter „Mahlzeit“ gibt es nur in der Suche. Im JSON-LD ist sie unzuverlässig: `keywords` enthält mal „Beilage“, „Vorspeise“ oder „Frühstück“, beim Tiramisu fehlt „Dessert“. `recipeCategory` ist mal „Dessert“, mal „Kochen“ oder „Kalt“. **Verlässlich sind die Tags im Seitenzustand** (`fullTags`, Liste aus `id` und `name`). Dort stehen Mahlzeit und Rezeptkategorie zusammen, z. B. Kürbis-Gulasch: Hauptspeise, Eintopf, Gemüse …; Tiramisu: Dessert, Creme …; Shake: Getränk, Shake (dazu Frühstück); Kartoffelsalat: Salat.
- Der Seitenzustand hat außerdem `servings`, `instructions` (ein Text mit Absätzen, teils nummeriert „1. …“), `ingredientGroups` (Überschrift und Zutaten mit `amount`, `unit`, `name`, `usageInfo`) und `isPlus`.
- `robots.txt`: `/rezepte/` ist für allgemeine Programme erlaubt (gesperrt sind nur Unterseiten wie Kommentare und Wertungen sowie eine lange Liste von KI-Crawlern). Die Nutzungsbedingungen habe ich noch nicht gelesen.

**Einfach Backen** (Bananenbrot):

- Links: `https://www.einfachbacken.de/rezepte/<slug>`. Der Slug ist die Quell-ID.
- Vollständiges JSON-LD: `recipeIngredient`, `recipeYield` („1 Brot“, also 1 Portion), `recipeInstructions` als Liste von `HowToStep` (mit geschützten Leerzeichen im Text), `recipeCategory` „Rührkuchen“, Nährwerte ohne Einheit („232“). Die Kategorie ist bei uns ohnehin immer „Dessert“.
- `robots.txt`: `/rezepte/` ist für allgemeine Programme erlaubt, gesperrt ist nur `/search/`. Die Nutzungsbedingungen habe ich noch nicht gelesen.

**Springform (Nachtrag 2026-12-20):** Chefkoch liefert die Form strukturiert im Seitenzustand: `applianceSizes` mit `{"id": "springform", "size": "SF-26"}` (auch bei Plus-Rezepten), meist zusätzlich im Text („Eine 26er Springform einfetten“). Einfach Backen liefert sie ebenfalls strukturiert, in den eingebetteten Seitendaten als `"backformSize": "26_rund"` (die Seite zeigt daraus die Auswahl „Backform: Ø 26 cm“, Hinweis von Fabian). Bei Rezepten ohne runde Form (z. B. Bananenbrot in der Kastenform) ist der Wert `null`. Bei einer Torte mit zwei Formen (Ø 20 und 26 cm) steht nur eine Größe drin (`20_rund`). Im Text der Schritte steht die Form zusätzlich. Der Chefkoch-Käsekuchen hat nur die Tags „Backen“ und „Kuchen“, keine Mahlzeit.

**Test mit dem Cookidoo-Zugang (2026-12-20):** Das alte Token in `dev/cookidoo/token.json` (vom 31.10.) war abgelaufen, Erneuern lehnte Cookidoo ab (Status 400). Getestet wurde darum mit einer Kopie des Tokens vom Pi, **ohne Erneuern** (Testskript bricht ab, wenn das Access-Token in weniger als 10 min abläuft, `cookidoo-api` erneuert schon 5 min vorher; Erneuern würde das Refresh-Token auf dem Pi ungültig machen). Drei Rezepte aus „Meine Woche“ (`r821223`, `r172508`, `r403864`), alle mit Schritten:

- `get_recipe_details` funktioniert mit dem Konto aus dem Cookidoo-Abgleich, die Schritte kommen vollständig (4, 8 und 6 Schritte).
- Je Rezept eine Gruppe mit leerem Titel. Der `title` eines Schritts ist nur seine Nummer („1“, „2“ …) und wird nicht übernommen.
- `formatted_text` enthält als Auszeichnung **nur `<nobr>`** (auch großgeschrieben und verschachtelt: `<NOBR><nobr>4 Sek./Stufe 6</nobr></NOBR>`). Darin stehen die Thermomix-Angaben, z. B. „3 Min./90°C/…/Stufe 1.5“, Mengen („250 g Wasser“) oder Maße („(5 mm)“).
- **Symbole als Zeichen aus dem privaten Unicode-Bereich** (Schrift von Cookidoo, ohne sie unlesbar): `U+E003` steht nach der Temperatur, also **Linkslauf**; `U+E002` steht anstelle der Stufe, also **Sanftrührstufe**. Beide werden beim Umwandeln in Text übersetzt („Linkslauf“, „Sanftrührstufe“). Andere Zeichen aus diesem Bereich (z. B. Teigstufe, Turbo) sind in den drei Rezepten nicht vorgekommen. Unbekannte werden entfernt und im Protokoll gemeldet, damit sie sich nachtragen lassen.
- Umlaute kommen als normales UTF-8, Entitäten sind nicht vorgekommen (trotzdem auflösen).
- Testdaten: nicht die Texte von Cookidoo ins Repo, sondern eigene, kurze Beispieltexte im selben Format (`<nobr>`, verschachtelt, beide Symbole, leere und gefüllte Gruppentitel).

**Zweiter Test mit dem Cookidoo-Zugang (2026-12-20)**, Rezepte von Fabian ausgewählt: `r754447` (Mexikanische Hähnchen-Bowl, 1 Gruppe, 4 Schritte), `r768490` (Buddha Bowl mit Pulled Chicken, 4 Gruppen, 11 Schritte), `r762571` (Meatballs Tikka Masala, 2 Gruppen, 9 Schritte). Die IDs sind kleingeschrieben (`R754447` → `r754447`).

- **Reihenfolge:** `step_groups` kommen in der Reihenfolge des Rezepts, die Schritte darin ebenso. Die Gruppentitel sind echte Abschnitte („Reis“, „Pulled Chicken“, „Gemüse“, „Joghurt-Koriander-Sauce“; „Fleischbällchen“, „Tikka Masala und Fertigstellung“), bei nur einer Gruppe ist der Titel leer.
- **Nummern:** Der `title` eines Schritts zählt **über die Gruppen hinweg weiter** (1–11, nicht in jeder Gruppe neu ab 1). Er wird nicht übernommen, die Kochen-Seite zählt selbst (Entscheidung 7).
- **Auszeichnung:** außer `<nobr>` auch `<strong>`, verschachtelt (`<strong><nobr>3 Sek./Stufe 8</nobr></strong>`). Darum werden alle Tags entfernt, nicht nur `<nobr>`.
- **Drittes Symbol:** `U+E001` in „`<nobr>`Teig `U+E001`/1 Min. 30 Sek.`</nobr>` kneten“, also die **Teigknetstufe**. Wird übersetzt: „Teig `U+E001`“ → „Teigstufe“. Bekannt sind damit `U+E001` (Teigstufe), `U+E002` (Sanftrührstufe), `U+E003` (Linkslauf).
- **Viertes Symbol (Pi-Test von 0.7.2, 2026-12-20):** `U+E031` in `r799378`: „`<strong><nobr>`Andicken `U+E031`/100°C`</nobr></strong>`“, also das Symbol des **Modus „Andicken“** hinter seinem Namen (wie bei „Teig `U+E001`“). Übersetzt in 0.7.3: „Andicken `U+E031`“ → „Andicken“, allein → „Andicken“. Beim Probelauf mit `--limit 3` war es noch unbekannt und wurde entfernt; die Schritte von `r799378` werden darum nach dem Update geleert und neu gefüllt.
- **Leerraum:** doppelte Leerzeichen im Text („dann  Messbecher“). Werden vereinheitlicht.
- Weitere Angaben, die als Text bleiben: Stufen mit Komma (`Stufe 0.5`), Temperatur oder „Varoma“ (`25 Min./Varoma/Stufe 1`), Zeiten in Minuten und Sekunden (`1 Min. 30 Sek.`).

So würde der Parser `r768490` speichern (gekürzt):

```
## Reis
Wasser, Salz und Öl in den Mixtopf geben, … 20 Min./100°C/Stufe 1 garen. …
## Pulled Chicken
Sojasauce, Sesamöl und Hähnchenbrust … 8 Min./100°C/Linkslauf/Stufe 0.5 garen. …
Hähnchen 4 Sek./Linkslauf/Stufe 4 zerkleinern und umfüllen.
## Gemüse
…
```

**Folgen für den Plan:**

- Cookidoo-Schritte kommen über die Anmeldung (`get_recipe_details`), nicht von der Seite; mit dem Konto vom Pi bestätigt. K2 und K3 sind entsprechend angepasst.
- Chefkoch: Kategorie aus `fullTags` im Seitenzustand. Titel, Zutaten und Schritte aus dem JSON-LD. Plus-Rezepte werden abgelehnt (Entscheidung 11).
- Einfach Backen: reines JSON-LD, wie in C1 geplant.

**Noch offen:** die Shell im Add-on-Container (Name `addon_<repo-hash>_tellerplan`, `docker exec` aus dem SSH-Add-on, Schutzmodus?). Das wird beim ersten Lauf auf dem Pi geprüft und kommt in `DOCS.md`.

### K2: Kochschritte von Cookidoo über die Anmeldung (0.7.1)

- [x] `cookidoo.py`: `CookidooAccount.recipe_steps(recipe_id)` ruft über `_run` `get_recipe_details` auf und gibt die `step_groups` als einfache Daten zurück (Gruppentitel, Schritttitel, HTML-Text). Fehler werden zu `CookidooError`, wie bei den übrigen Aufrufen. Die ID wird wie bei `recipe_page` geprüft.
- [x] `modules/importers/cookidoo_steps.py` ist reine Logik: Es macht aus den Gruppen eine Liste von Schritten. Tags werden entfernt (`<nobr>` in jeder Schreibweise, verschachtelt), Entitäten aufgelöst, Leerraum vereinheitlicht. Thermomix-Symbole werden übersetzt: `U+E003` → „Linkslauf“, `U+E002` → „Sanftrührstufe“ (aus „Stufe \ue002“ wird „Sanftrührstufe“), `U+E001` → „Teigstufe“ (aus „Teig \ue001“ wird „Teigstufe“). Alle Tags werden entfernt (`<nobr>`, `<strong>`). Gruppentitel werden zu `## `-Zeilen, bei nur einer Gruppe entfällt die Überschrift (Entscheidung 7). Unbekannte Zeichen aus dem privaten Bereich werden entfernt und protokolliert. Der Schritttitel (nur die Nummer) wird nicht übernommen. Ein Gruppentitel wird als eigene Zeile vorangestellt (Entscheidung 7). Die Grenzen sind `MAX_STEP_LENGTH` und `MAX_STEPS`. Der Text der API gilt als nicht vertrauenswürdig.
- [x] Format von `formatted_text` mit dem echten Zugang geprüft (K1, 2026-12-20).
- [x] `instruction_steps` in `modules/recipes/service.py` und die Kochen-Seite (`recipes/cook.html`): `## `-Zeilen erscheinen als Zwischenüberschrift ohne Nummer, die Nummerierung der Schritte läuft durch (z. B. ein `<ol>` je Abschnitt mit `start`). Hinweis im Rezeptformular, wie man einen Abschnitt einträgt.
- [x] Das Format „tellerplan-recipes“ bekommt das optionale Feld `instructions` (Liste). `FORMAT_VERSION` bleibt 1, weil ältere Dateien ohne das Feld gültig bleiben.
- [x] `import_document`: Neue Rezepte bekommen die Schritte. Bei vorhandenen Rezepten, gefüllte Platzhalter eingeschlossen, setzt `_with_instructions` die Schritte des Entwurfs nur, wenn das Rezept noch keine hat (Entscheidung 1).
- [x] Platzhalter füllen (`web/cookidoo_fill.py`): Zusätzlich zur Seite werden die Schritte geholt und in den Entwurf gelegt. Scheitert nur der Abruf der Schritte, wird der Platzhalter trotzdem gefüllt, ohne Schritte; das Hilfsskript holt sie später nach.
- [x] Regel 2 in `CLAUDE.md` und [[Architektur]] erweitern (Entscheidung 4).
- [x] Tests mit einer Attrappe für `recipe_steps` und eigenen Beispieltexten: Gruppen mit und ohne Titel, `<nobr>`/`<NOBR>`/`<strong>` verschachtelt, alle drei Symbole, ein unbekanntes Symbol, doppelte Leerzeichen, durchlaufende Nummern über mehrere Gruppen, Kochen-Seite mit Abschnitten (Überschrift ohne Nummer, Schritte nummeriert 1–n), Entitäten, Grenzen für Länge und Anzahl, leere Antwort; neues Rezept mit Schritten; Platzhalter füllen bringt Schritte mit; Abruf der Schritte scheitert, der Platzhalter wird trotzdem gefüllt; erneuter Import mit anderen Schritten lässt vorhandene Schritte unverändert; erneuter Import füllt leere Schritte.

**Umgesetzt in 0.7.1 (2026-12-20):** `cookidoo.CookidooAccount.recipe_steps` mit `RecipeSteps` und `RecipeStepsMissingError` (unlesbare Antwort oder 404 betrifft nur dieses Rezept, alles andere gilt als „nicht erreichbar“), `modules/importers/cookidoo_steps.py` (`step_text`, `steps_from_groups`), Abschnitte über `instruction_lines` und `SECTION_PREFIX` in `modules/recipes/service.py`, Kochen-Seite mit `li.cook-section`, Hinweis im Rezeptformular, `_with_instructions` setzt Schritte nur bei leeren Schritten, `web/cookidoo_fill.py` holt die Schritte beim Füllen (`StepLoader`). Tests: `tests/test_cookidoo_steps.py` (neu) sowie Ergänzungen in `test_cookidoo.py`, `test_importers.py`, `test_recipes.py` und `test_cookidoo_fill.py`; 881 Tests grün. Gegenprobe mit den sechs echten Antworten aus K1: keine Tags, Symbole oder doppelten Leerzeichen übrig, Abschnitte an der richtigen Stelle. Ergänzungen zum Plan:

- Nach einem unbekannten Symbol wird ein doppelter Schrägstrich zusammengezogen („1 Min./⟨Symbol⟩/Stufe 4“ → „1 Min./Stufe 4“).
- Ein Schritt, der mit „#“ beginnt, verliert die Rauten, damit ihn die Kochen-Seite nicht für eine Überschrift hält.
- Abschnitte nur bei mehr als einer Gruppe; eine Gruppe ohne Schritte fällt samt Überschrift weg.

### K3: Hilfsskript für den Bestand (0.7.2)

- [x] `modules/importers/service.py`: `fill_missing_instructions(session, source, drafts)` schreibt nur `recipe.instructions` und nur, wenn sie leer sind (Entscheidungen 1 und 5). Sie gibt zurück, wie viele Rezepte gefüllt wurden, welche schon Schritte hatten und welche auf der Seite keine Schritte haben.
- [x] `scripts/fetch_cookidoo_steps.py` (wie `scripts/import_inventory.py`): Es liest `settings` wie die App (`TELLERPLAN_OPTIONS`, im Add-on `/data/options.json`) und wählt die Cookidoo-Rezepte mit leeren Schritten aus. Die Schritte holt es nacheinander über `cookidoo.CookidooAccount.recipe_steps` (K2), gedrosselt auf 1 Abruf/s, mit Titelprüfung gegen den Titel aus `get_recipe_details` (Entscheidung 6). Ohne verbundenen Cookidoo-Zugang bricht es mit einer klaren Meldung ab. Es schreibt in kleinen Blöcken fest, damit die laufende App nicht lange gesperrt ist und ein Abbruch den Fortschritt behält. Ist Cookidoo nicht erreichbar, bricht es ab. Am Ende steht eine Zusammenfassung auf der Konsole (gefüllt, ohne Schritte bei Cookidoo, übersprungen mit Grund).
- [x] Optionen des Skripts: `--dry-run` zeigt nur, welche Rezepte betroffen wären, ohne Abruf; `--limit N` begrenzt die Zahl der Seiten für einen ersten Probelauf.
- [x] Mehrfach ausführbar: Ein zweiter Lauf findet nur noch Rezepte, die beim ersten leer geblieben sind.
- Keine eigene Sicherung im Skript (entschieden 2026-12-20): Vor dem Lauf wird von Hand eine HA-Sicherung angelegt, das genügt.
- [x] Tests mit einer Attrappe für `recipe_steps`: Nur leere Rezepte werden abgerufen und gefüllt. Rezepte mit Schritten bleiben byte-gleich, ohne Abruf. Alle anderen Felder bleiben unverändert (Titel, Portionen, Zutaten, Kategorie, Notiz, Vergleichswerte, Tagebuch-Snapshot). Rezepte anderer Quellen werden nicht angefasst. Ein falscher Titel wird übersprungen. Eine Antwort ohne Schritte lässt das Rezept leer. Ein Abbruch bei `CookidooError` behält den Fortschritt. `--dry-run` schreibt nichts. Ein zweiter Lauf ändert nichts mehr. Die Netzsperre in den Tests bleibt aktiv.

**Umgesetzt in 0.7.2 (2026-12-20):** `scripts/fetch_cookidoo_steps.py` (`fill_steps`, `--dry-run`, `--limit`), `list_without_instructions` in `modules/recipes/service.py`, `fill_missing_instructions` in `modules/importers/service.py`, Aufruf in `DOCS.md`, `CLAUDE.md` und [[Docker]]. Tests in `tests/test_fetch_cookidoo_steps.py`; 890 Tests grün. Ergänzungen zum Plan:

- Statt einer Funktion `fill_missing_instructions(session, source, drafts)` gibt es zwei kleine Bausteine: die Abfrage `list_without_instructions` (Quelle mit Quell-ID und Zutaten, Schritte leer) und `fill_missing_instructions(recipe, lines)`, die nur leere Schritte setzt. Die Steuerung (Abruf, Drosselung, Blöcke) liegt im Skript.
- Platzhalter (ohne Zutaten) nimmt das Skript nicht, sie bekommen ihre Schritte beim Füllen.
- Fund beim Testen: `trim()` entfernt in SQLite nur Leerzeichen; Schritte aus Leerzeilen galten dadurch als vorhanden. Die Abfrage gibt die Zeichen jetzt ausdrücklich mit.
- Vor dem Schreiben prüft das Skript erneut, dass die Schritte noch leer sind (falls jemand währenddessen welche einträgt).
- Ohne verbundenen Cookidoo-Zugang bricht es mit einer Meldung ab (Rückgabe 2), bei Ausfall von Cookidoo mit Rückgabe 1 und behält das Gefüllte. `--dry-run` geht auch ohne Verbindung.
- Das Skript führt keine Migration aus; das erledigt die App beim Start.

**Nachgebessert in 0.7.3 (2026-12-20, nach dem Probelauf auf dem Pi):** Die Ausgabe nennt jedes gefüllte, übersprungene und bei Cookidoo leere Rezept mit Tellerplan-ID, Cookidoo-ID und Titel; die Zählung steht am Ende, damit sie im Terminal sichtbar bleibt (vorher war bei `--dry-run` der Anfang der Liste weggescrollt und „Gefüllt: 3“ nannte keine Rezepte). Dazu das Symbol `U+E031` (Andicken).

**Lauf auf dem Pi (2026-12-20, 0.7.3):** 175 Cookidoo-Rezepte ohne Kochschritte gefunden, 173 gefüllt, keines ohne Schritte bei Cookidoo, 2 wegen der Titelprüfung übersprungen: `r244510` (Cookidoo hängt „(饺子)“ an den Titel) und `r498851` (in Tellerplan „Kräuterquark (je 100 g)“, bei Cookidoo „Kräuterquark“). Beide sind die richtigen Rezepte; sie wurden einmalig per Befehl im Container mit `steps_from_groups` und `fill_missing_instructions` gefüllt, ohne Titelprüfung (12 und 2 Zeilen). Die Titelprüfung im Skript bleibt streng, damit nie Schritte eines fremden Rezepts landen. Der Bestand ist damit vollständig, das Skript wird nicht mehr gebraucht. Kochen-Seite mit Abschnitten auf dem Pi geprüft (r799378: erste Gruppe bei Cookidoo ohne Titel, darum ohne Überschrift, zweite „Pfeffersauce“).

### K4: Kategorie „Vorspeise“, auf der Rezeptseite ausgeblendet (0.7.4)

- [x] „Vorspeise“ in die Vorgabe von `recipe_categories` aufnehmen (`config.yaml`, `dev/options.example.json`, `DOCS.md`). `test_config_consistency.py` muss weiter grün sein.
- [x] Neue Option `hidden_recipe_categories` (Liste, Vorgabe `["Vorspeise"]`) in `settings.py`, `config.yaml`, `dev/options.example.json` und `DOCS.md`. Nur Werte aus `recipe_categories` gelten, andere werden ignoriert.
- [x] Rezeptseite (`recipes/list.html`, `ranking.js`): Unter „Alle“ fehlen die ausgeblendeten Kategorien. Der Chip der Kategorie zeigt sie, „★ Favoriten“ zeigt Favoriten ohne die ausgeblendeten Kategorien. Ohne JavaScript bleibt die Liste vollständig.
- [x] Prüfen, ob die Rezeptauswahl im Plan und beim Eintragen (`picker.js`) dieselbe Regel braucht. Entschieden: Dort bleibt die Suche vollständig, damit man eine Vorspeise für eine Feier auch ohne Umweg einplanen kann.
- [x] Tests: Die Seite gibt die ausgeblendeten Kategorien an `ranking.js` weiter (z. B. als `data-hidden`), eine leere Option blendet nichts aus, ein unbekannter Wert wird ignoriert.
- [x] Prüfen, ob eine neue Kategorie irgendwo im Code oder in Migration 0013 als feste Liste steckt. Ergebnis: nein; Migration 0013 und `CATEGORY_NAMES` benennen nur die alten Sammelkategorien um.
- [x] Auf dem Pi „Vorspeise“ in `recipe_categories` der Add-on-Konfiguration ergänzen; `hidden_recipe_categories` kommt mit der Vorgabe (siehe Test auf dem Pi).

**Umgesetzt in 0.7.4 (2026-12-20):** `Settings.hidden_recipe_categories` mit Vorgabe aus `DEFAULT_HIDDEN_RECIPE_CATEGORIES`, dazu `Settings.hidden_categories` (Schnittmenge mit `recipe_categories`). Die Rezeptliste markiert jede Zeile einer ausgeblendeten Kategorie mit `data-hidden`; `ranking.js` lässt sie weg, solange kein Kategorie-Chip gewählt und das Suchfeld leer ist. Ergänzung zum Plan: **Die Suche findet auch ausgeblendete Rezepte**, aus demselben Grund wie beim Eintragen (wer „Bruschetta“ tippt, sucht sie). Tests in `tests/test_hidden_categories.py`; 900 Tests grün.

### S1: Springform (0.7.5)

- [x] Migration 0022: `recipe.springform_cm` (Zahl, leer = keine Springform bzw. unbekannt) und `recipe.springform_source_cm` (Form der Quelle, für den Hinweis auf der Kochen-Seite). Alembic, nie von Hand.
- [x] Option `default_springform_cm` (Vorgabe 28) in `settings.py`, `config.yaml`, `dev/options.example.json` und `DOCS.md`.
- [x] `modules/recipes/service.py`: `rescale_springform(session, recipe, target_cm)` multipliziert Mengen und Standardportionen mit (Ziel/Quelle)² und setzt `springform_cm`. Nur bei bekannter Form und Ziel ≠ Form. Die Mengen werden genau gespeichert, gerundet wird nur in der Anzeige.
- [x] Format „tellerplan-recipes“: optionales Feld `springform_cm`. Der Import setzt es nur bei einem neuen Rezept oder wenn das Rezept noch keine Form hat (wie Entscheidung 1).
- [x] Rezeptansicht: Zeile „Springform 26 cm“ mit dem Knopf „Auf 28 cm umrechnen“ (Zielwert änderbar), davor eine Bestätigung mit Faktor und neuen Portionen. Die Form lässt sich im Rezeptformular von Hand eintragen. Kochen-Seite: Hinweis nach Entscheidung 10.
- [x] Wer darf umrechnen? Wie beim Bearbeiten von Rezepten (Rollen aus 0.6.0).
- [x] Tests: Faktor 26 → 28, Mengen und Portionen skaliert, Nährwerte pro Portion gleich, Zeile ohne Menge unverändert, zweites Umrechnen auf dieselbe Größe ändert nichts, ohne bekannte Form kein Knopf, Tagebuch-Snapshot und Planportionen unverändert, Rolle ohne Bearbeitungsrecht abgelehnt.

**Umgesetzt in 0.7.5 (2026-12-22):** Migration 0022, `Settings.default_springform_cm` (10–40), in `modules/recipes/service.py` `valid_springform`, `springform_rescale` (Vorschau als `SpringformRescale` mit `factor` und `servings_after`), `rescale_springform` und `is_rescaled`. Der Importer übernimmt `springform_cm` nur bei einem Rezept ohne Form. Seiten: Feld „Springform“ im Rezeptformular, Zeile mit Zielgröße und „Umrechnen“ auf der Rezeptseite, Bestätigungsseite `/recipes/{id}/springform` (Faktor, Portionen vorher und nachher, jede Menge nachher), Hinweis auf der Kochen-Seite. Tests in `tests/test_springform.py`; 940 Tests grün. Ergänzungen zum Plan:

- **Rollen:** Rezepte bearbeiten darf jeder freigegebene Benutzer, nur Löschen ist Verwaltern vorbehalten. Umrechnen folgt dem Bearbeiten, ein Test bestätigt, dass ein Benutzer ohne Admin-Rechte umrechnen darf. Den Fall „Rolle ohne Bearbeitungsrecht“ gibt es darum nicht.
- **Form der Quelle:** `springform_source_cm` wird beim ersten Umrechnen gesetzt und bleibt bei weiteren (26 → 28 → 30 zeigt „Quelle: 26 cm“). Zurück auf die Form der Quelle heißt nicht mehr umgerechnet, der Hinweis entfällt. Wer die Form im Formular von Hand ändert, legt fest, dass die Mengen zu dieser Form passen; der Hinweis entfällt dann ebenfalls.
- **Gültige Größen:** ganze Zahlen von 10 bis 40 cm (`SPRINGFORM_MIN_CM`, `SPRINGFORM_MAX_CM`). Andere Werte lehnt das Formular mit Meldung ab, der Import übergeht sie still.
- Gespeichert werden Menge und Grammzahl genau, der Originaltext der Zeile bleibt. Das Umrechnen geht auch ohne JavaScript (GET für die Vorschau, POST zum Umrechnen).

### C1: Importer Chefkoch (0.7.6)

Nach Entscheidung 13 über die API statt über die Seite. Die ursprüngliche Liste bleibt zum Nachlesen stehen; was entfällt, ist durchgestrichen bzw. unten erklärt.

- [ ] ~~Das Lesen des JSON-LD (`recipe_data`, `clean_text`, `_servings`, `_duration`, `_reference`) wandert aus `cookidoo_page.py` in ein gemeinsames `modules/importers/schema_recipe.py`. `cookidoo_page.py` nutzt es danach ebenfalls. Neu dazu kommt `_instructions(data)` für `recipeInstructions`: `HowToStep`, `HowToSection` (Entscheidung 7), einfacher Text und eine Liste von Texten. Texte werden gesäubert, auch geschützte Leerzeichen und Leerzeichen am Ende.~~ Entfällt für Chefkoch; das gemeinsame JSON-LD kommt mit C2, falls Einfach Backen es braucht.
- [x] ~~`modules/importers/chefkoch_page.py`~~ `modules/importers/chefkoch_recipe.py`: reine Logik, API-Antwort → Entwurf mit Kochschritten, Quelle `chefkoch`. Die Quell-ID kommt aus dem eingegebenen Link bzw. der ID und muss zur Antwort passen.
- [x] ~~Die Tags für die Kategorie kommen aus `fullTags` in `__NUXT_DATA__` (K1). Dafür gibt es einen kleinen, begrenzten Leser für das Devalue-Format.~~ `fullTags` steht direkt in der API-Antwort, kein Devalue-Leser nötig.
- [x] Abruf außerhalb des Fachmoduls: `chefkoch.py` neben `cookidoo.py`, `aiohttp`, `GET` ohne Anmeldung, keine Weiterleitungen, Zeitgrenze, höchstens 1 MiB, nur Status 200, Link nur aus einer geprüften ID (nur Ziffern). ~~Den allgemeinen Teil teilen sich Cookidoo und die neuen Quellen.~~ Nicht geteilt, siehe unten.
- [x] Kategorie aus Mahlzeit und Rezeptkategorie der Seite, mit den Regeln aus Entscheidung 9. Tests für jede Regel, für die Reihenfolge (ein Salat als Beilage wird „Salat“, nicht „Beilage“; ein Kuchen ohne Mahlzeit wird „Dessert“) und für einen Wert, der nicht in den Optionen steht.
- [x] Plus-Rezepte (`isPlus` ~~im Seitenzustand oder kein JSON-LD~~ in der API-Antwort) mit Hinweis ablehnen (Entscheidung 11). Test dafür.
- [x] Springform aus `applianceSizes` ~~im Seitenzustand~~ in der API-Antwort (`{"id": "springform", "size": "SF-26"}` → 26 cm, K1). Andere Formen (Kastenform, Blech) vorerst nicht.
- [x] Unterschiede im Zeilenformat fängt der Zeilenparser ab, nicht der Importer.
- [x] Tests mit ~~einer gekürzten Testseite~~ einer gekürzten API-Antwort (eigene Texte): Entwurf mit Schritten, fremde Links abgelehnt, Nährwerte nur in `reference`, ein erneuter Import legt nichts doppelt an und überschreibt keine Schritte.
- [x] Liste aus Links oder IDs (Entscheidung 14) unter Einstellungen → Importieren.

**Umgesetzt in 0.7.6 (2026-12-22):**

- `chefkoch.py`: `ChefkochClient.recipe(id)`, Fehler als `ChefkochError` (nicht erreichbar, Status ≠ 200/404 → Lauf abbrechen) bzw. `ChefkochRecipeMissingError` (404, unlesbar, zu groß → nur dieses Rezept).
- `modules/importers/chefkoch_recipe.py`: `recipe_id_from` (Link von `www.`/`m.`/`chefkoch.de` mit `/rezepte/<ID>` oder nackte ID), `parse_list` (je Zeile, ohne Doppelte, `#` für Notizen), `category_from_tags` (Entscheidung 9), `draft_from_api`. Zutatenzeilen werden aus den Feldern so gebaut, wie Chefkoch sie zeigt („1 m.-große Zwiebel(n)“, „n. B. Salz“); Gruppenüberschriften („Für den Teig:“) fallen weg. Schritte: ein Absatz je Schritt, Nummern „1.“ vorne fallen weg. Vergleichswerte nur bei `servingBasis` „portion“ (bei Kuchen gelten die Werte oft pro Stück). Gesamtzeit in die Notiz wie bei Cookidoo.
- `web/chefkoch_import.py`: `import_chefkoch` holt die IDs der Liste nacheinander, 1 Abruf/s, höchstens 20 je Lauf. Schon importierte Rezepte werden nicht abgerufen und nicht geändert. Plus, 404 oder unlesbar → übersprungen mit Grund; Chefkoch nicht erreichbar → Abbruch. Was offen bleibt, steht danach wieder im Feld.
- Seite: Einstellungen → Importieren → „Rezepte von Chefkoch“ (nur Verwalter, wie alle Importe), Ergebnis mit Links zu den neuen Rezepten.
- Zeilenparser: Mehrzahl in Klammern („Zwiebel(n)“, „Ei(er)“) fällt weg statt Notiz „n“/„er“; Größen nach der Menge („m.-große“, „kleine“, „große“ …) und „n. B.“/„etwas“ am Anfang einer Zeile ohne Menge werden Notiz. Gilt für alle Quellen, auch für neue Cookidoo-Zeilen („1 große Zwiebel“ → Zwiebel); vorhandene Zeilen und gelernte Zuordnungen ändern sich nicht.
- Tests: `test_chefkoch.py`, `test_chefkoch_recipe.py`, `test_chefkoch_import.py`, Ergänzungen in `test_line_parser.py` und `test_roles.py`; 1049 Tests grün (mit dem Hochrechnen). Live geprüft mit der API (Käsespätzle, Käsekuchen mit Springform 26, ein Plus-Rezept abgelehnt) in einer Wegwerf-Datenbank.

**Abweichungen vom Plan:**

- Den Abruf teilen sich Cookidoo und Chefkoch nicht: Chefkoch braucht JSON statt HTML, und die Cookidoo-Tests ersetzen `cookidoo.ClientSession` direkt. Ein gemeinsamer Helfer hätte nur zehn Zeilen gespart.
- Kategorie „Salat“ schon beim Tag „Salat“ allein (Ergänzung zu Entscheidung 9) und Hochrechnen auf `import_min_servings` beim Anlegen (Entscheidung 15, `scale_to_servings` in `modules/recipes/service.py`, gleicher Kern wie das Springform-Umrechnen).

**Probe mit Fabians Kochbuch (2026-12-22):** Liste mit 42 IDs, alle erkannt und über die API lesbar, kein Plus-Rezept, keines fehlt. Kategorien: 33 Hauptgericht, je 2 Snack, Salat und Vorspeise, je 1 Dessert und Beilage, Taboulé erst nach der Ergänzung „Salat“. Flammkuchen und Mercimek Köfte kommen als „Vorspeise“ (erste Mahlzeit bei Chefkoch) und werden von Hand umgestellt. 13 der 42 haben weniger als 4 Portionen und würden hochgerechnet. Ein zufälliges Rezept (Zucchini-Möhren-Puffer, 356561121031364) wurde vollständig in eine Wegwerf-Datenbank importiert: Link mit Titel, 12 Zeilen sauber zerlegt, 5 Schritte, Vergleichswerte pro Portion; ein zweiter Lauf meldete „schon vorhanden“.
- Den Import einzelner Links auf der Rezeptliste für alle Benutzer bringt C3.

### C2: Importer Einfach Backen (0.7.9)

- [x] Wie C1 mit `einfachbacken_page.py`, Quelle `einfachbacken` und nur Links von `einfachbacken.de`. Kategorie immer „Dessert“ (Entscheidung 9).
- [x] Springform aus `backformSize` in den eingebetteten Seitendaten (`"<cm>_rund"` → cm, `null` oder eine andere Form → leer). Kommen im Text der Schritte mehrere Größen vor (Torte mit zwei Formen), bleibt die Form leer und wird von Hand eingetragen, weil sich das Rezept nicht mit einem Faktor umrechnen lässt.
- [x] Tests wie bei C1.

**Umgesetzt in 0.7.9 (2026-12-24):**

- `einfachbacken.py` holt die Seite zum Slug (höchstens 3 MiB, eine Seite hat rund 900 KB). Weiterleitungen werden nicht verfolgt; ein alter Link (z. B. `donauwelle`) wird mit dem Hinweis auf den neuen Link übersprungen.
- `modules/importers/schema_recipe.py` liest das JSON-LD für Cookidoo und Einfach Backen. Neu: `@graph` (so liefert es Einfach Backen) und `recipeInstructions`. `modules/importers/link_list.py` liest die Listen beider Quellen.
- `web/recipe_import.py` ist der gemeinsame Ablauf; `web/chefkoch_import.py` und `web/einfachbacken_import.py` liefern nur noch Abruf und Entwurf. C3 kann darauf aufsetzen.
- Seite: Einstellungen → Importieren → „Rezepte von Einfach Backen“ (nur Verwalter).

**So läuft der Abruf:**

1. Aus dem Link wird nur der Slug übernommen (`bananenbrot`) und daraus die Adresse neu gebaut. Ein einzelner `GET` ohne Anmeldung holt die normale HTML-Seite, dieselbe wie im Browser (rund 900 KB). Bilder und Skripte werden nicht nachgeladen, JavaScript wird nicht ausgeführt.
2. Im HTML steht ein Block `<script type="application/ld+json">` für Suchmaschinen (`schema.org/Recipe` unter `@graph`). Daraus kommen Titel, Portionen, Gesamtzeit, Zutatenzeilen, Kochschritte und Vergleichswerte.
3. Die Springform fehlt in diesem Block und kommt aus den internen Seitendaten (`"backformSize": "26_rund"`). Ändert sich deren Aufbau, bleibt die Form leer und wird von Hand eingetragen; der übrige Import läuft weiter.
4. Gespeichert wird nur das Rezept, nicht die Seite.

**Warum keine API wie bei Chefkoch (2026-12-24):** Im Code der Website steckt eine GraphQL-Schnittstelle (`/graphql`), gedacht für die eigene Website; ob sie ohne Anmeldung antwortet, ist nicht getestet. `robots.txt` sperrt `/api/`, die Rezeptseiten unter `/rezepte/` nicht. Die Seite enthält schon alles Nötige, und `schema.org` ist als Standard stabiler als eine interne Schnittstelle. Es bleibt darum bei der Seite und bei ganzen Links als Eingabe.

**Abweichungen von Entscheidung 15 und K1** (Stichprobe mit 5 Rezepten):

- Einfach Backen nennt als Portionen oft das ganze Gebäck („1 Brot“, „1 Torte“, „1 Blech“). Nur echte Portionen („Portionen“, „Stücke“, „Personen“) werden auf `import_min_servings` hochgerechnet, sonst würden aus einem Brot vier.
- Aus demselben Grund kommen die Vergleichswerte nur bei echten Portionen mit; bei „1 Brot“ gelten sie für ein Stück.
- Die Stückzahl („ergibt ca. 12 Stücke“) steht oft nur im Text des letzten Schritts und wird nicht übernommen, sondern von Hand eingetragen.

### C3: Import per Link in der Oberfläche (0.7.10)

- [x] Auf der Rezeptliste gibt es „Rezept aus Link importieren“: Link einfügen, die Quelle wird am Host erkannt (Cookidoo, Chefkoch, Einfach Backen), sonst kommt eine verständliche Meldung. Danach geht es direkt ~~zur Zuordnen-Seite des neuen Rezepts~~ zum neuen Rezept.
- [x] Ein Link, der schon importiert ist, öffnet das vorhandene Rezept (gleiche Quelle und Quell-ID) und legt nichts neu an.
- [x] Kategorie nach Entscheidung 9, ~~auf der Zuordnen-Seite~~ am Rezept unter „Bearbeiten“ änderbar. Cookidoo-Links ohne Kategorie, wie bisher.
- [x] Tests: jede Quelle, ein unbekannter Host, ein doppelter Link, Rollen.

**Umgesetzt in 0.7.10 (2026-12-24):**

- Rezeptliste → „Aus Link“ öffnet die Seite `/recipes/from-link` (`web/pages/recipe_link.py`), für alle Benutzer. Der Ablauf ist derselbe wie bei den Listen (`web/recipe_import.py`).
- Cookidoo: `modules/importers/cookidoo_link.py` erkennt Links aller Länder, abgerufen wird die Seite in der eingestellten Sprache. Kochschritte kommen nur mit verbundenem Zugang mit; ohne ihn kommt das Rezept ohne Schritte. Ein leerer Platzhalter aus „Meine Woche“ mit derselben ID wird gefüllt.
- **Abweichung:** Nach dem Import öffnet sich das Rezept, nicht „Zuordnen“. Eine Zuordnen-Seite je Rezept gibt es nicht; am Rezept stehen Zutaten, offene Zuordnungen mit Link zu „Zuordnen“ und die Kategorie beisammen.

### C4: Eigene Rezepte – Filter nach Quelle und Dateiformat (0.7.10)

Wunsch von Fabian (2026-12-24).

- [x] Rezeptliste: Chips „Eigene“, „Cookidoo“, „Chefkoch“, „Einfach Backen“ (nur vorkommende, ab zwei Quellen), kombinierbar mit Kategorie, Favoriten und Suche; ein zweiter Tipp hebt den Filter auf. Ausgeblendete Kategorien bleiben auch hier ausgeblendet. Die Rezeptseite nennt die Quelle. Keine Migration, `recipe.source` gibt es schon.
- [x] Dateiformat für eigene Rezepte: das vorhandene `tellerplan-recipes` (JSON) mit `"source": "manual"`, kein zweites Format. Beschreibung, Vorlage für eine KI und Begründung in [[Datenpflege#Eigene Rezepte als Datei]], Beispiel in `docs/beispiele/eigene_rezepte.json`.
- [x] Tests: `test_recipe_sources.py` (Chips, Quelle je Zeile, Import der Beispieldatei).

### C5: Laufanzeige beim Import (0.7.10)

Wunsch von Fabian (2026-12-24): Während des Abrufs wirkte die Seite hängen geblieben.

- [x] Beim Absenden sperrt `static/import.js` alle Import-Knöpfe und zeigt „Import läuft, bitte warten …“ mit Laufzeit. Bewusst kein Fortschritt je Rezept: Dafür müsste der Import im Hintergrund laufen.
- [x] Der Server lässt nur einen Import zugleich zu (`_exclusive` in `web/pages/imports.py`). Ein zweiter bekommt den Hinweis „Es läuft schon ein Import“.

### E1: Prüfung vor dem Senden an Bring (0.7.12)

Wunsch von Fabian (2026-12-26), Entscheidung 16. Heute sendet „🛒 Einkaufsliste“ im Plan mit einem Klick sofort alle noch nicht gesendeten Rezepte. Fehlt eines oder stimmen die Portionen nicht, stehen falsche Mengen in Bring.

- [x] „🛒 Einkaufsliste“ im Plan öffnet die Seite `/plan/shopping`, statt sofort zu senden.
- [x] Oben auf der Seite „Stimmen Rezepte und Portionen?“: je noch nicht gesendetem Planeintrag Tag, Titel, Portionen (Eingabefeld) und ein Haken (vorbelegt: an). Link „+ Einplanen“ für fehlende Rezepte. Darunter wie bisher die Artikel.
- [x] „Mengen neu berechnen“ speichert die Portionen und zeigt die Artikel der angehakten Rezepte. „Bestätigen und an Bring senden“ speichert die Portionen und sendet nur die angehakten Rezepte.
- [x] Ein Rezept ohne Haken bleibt im Plan und gilt weiter als nicht gesendet. Ist kein Rezept angehakt, wird nichts gesendet.
- [x] Gesendet werden genau die bestätigten Einträge (IDs im Formular). Was währenddessen in den Plan kommt, bleibt offen.
- [x] „Alles erneut senden“ läuft über dieselbe Prüfung.
- [x] Platzhalter ohne Zutaten sind gekennzeichnet, lassen sich nicht anhaken und werden nie als gesendet markiert (B6).
- [x] Portionen auch im Plan ändern (bisher nur Löschen und neu Einplanen): neue Funktion `set_servings` in `modules/planner/service.py`, nur Werte über 0 wie bei `add_entry`. Ist der Eintrag schon gesendet, sagt ein Hinweis, dass die Mengen in Bring nicht angepasst werden.
- [x] `build_shopping_list` in `modules/shopping/service.py` bekommt eine Auswahl von Eintrag-IDs. Fortschritt, Ergänzen vorhandener Artikel und Abhaken je Rezept bleiben, wie sie sind. Keine Migration.
- [x] Für alle Benutzer (wie das Senden heute), auch ohne JavaScript nutzbar.
- [x] Tests: Der Klick im Plan sendet nichts; geänderte Portionen ändern Plan und Mengen; ein ausgelassenes Rezept bleibt offen; ungültige Portionen ergeben eine Meldung und senden nichts; ein neuer Eintrag während der Prüfung bleibt offen; erneut senden; Platzhalter; Benutzer ohne Admin-Rechte.

**Umgesetzt in 0.7.12 (2026-12-26):** Prüfung in `web/pages/shopping.py` und `plan/shopping.html`, `entry_ids`, `candidates` und `placeholders` in `modules/shopping/service.py`, `set_servings` in `modules/planner/service.py`, „Portionen ändern“ im Plan. Tests in `tests/test_shopping_check.py`. Ergänzungen zum Plan:

- Die Eingabetaste rechnet neu, sie sendet nie. Auch ein Klick auf den alten Knopf in einer noch offenen Planseite sendet nichts.
- Läuft schon ein Senden, wird nichts gespeichert und nichts gestartet; die Prüfung ist so lange ausgeblendet.
- Eingeplant während der Prüfung: Nach „Mengen neu berechnen“ erscheint das Rezept angehakt in der Liste.
- Unveränderte Portionen werden nicht neu gespeichert, damit krumme Werte nach dem Umrechnen einer Springform genau bleiben. „nan“ und „inf“ lehnen jetzt alle Zahlenfelder ab.
- Platzhalter, die vor dieser Version schon als gesendet markiert wurden, bleiben markiert. Fehlen ihre Zutaten in Bring, hilft „Alles erneut senden“ mit nur diesem Rezept angehakt.

### E2: Ausgewählte Vorratsartikel ab großer Menge auf die Einkaufsliste (0.7.13)

Wunsch von Fabian (2026-12-26), Entscheidung 17. Baut auf E1 auf.

- [x] Einstellungen, neben der Vorratsliste: Knopf „Vorrat für große Mengen auswählen“ (nur Verwalter, wie die übrigen Optionen). Er lädt die Vorratsliste, jeder Eintrag hat einen Haken, zu Beginn ist keiner gesetzt. Darüber die Grenze in Gramm.
- [x] Neue Optionen (Regel 6) in `settings.py`, `config.yaml`, `dev/options.example.json` und `DOCS.md`: `pantry_buy_keywords` (die angehakten Stichwörter, Vorgabe leer) und `pantry_max_grams` (Vorgabe 500). Es gelten nur Stichwörter, die auch in `pantry_keywords` stehen; wird eines dort entfernt, ist der Artikel ohnehin kein Vorrat mehr.
- [x] `modules/shopping/service.py`: Gramm je ausgewähltem Vorratsartikel über alle Rezepte der Auswahl summieren, umgerechnet auf die geplanten Portionen. Die Grammzahl kommt aus `effective_grams` in `modules/recipes/service.py` (rechnet auch EL, TL und ml um); ohne zugeordnetes Lebensmittel zählen nur Angaben in g und kg. Zeilen ohne bekannte Grammzahl zählen nicht mit.
- [x] Liegt die Summe über der Grenze, wandert der Artikel mit seiner ganzen Menge vom Vorrat auf die Liste. Welche Artikel das sind, wird einmal für die ganze Auswahl bestimmt und gilt dann auch beim Senden Rezept für Rezept: Dort liegt jedes einzelne Rezept oft unter der Grenze (300 g + 300 g Mehl).
- [x] Vergleich auf der Prüfseite aus E1: Für jede ausgewählte Zutat, die in den angehakten Rezepten vorkommt, stehen dort benötigte Menge, Grenze und Ergebnis („Mehl: 750 g von 500 g, wird gekauft“, „Zucker: 200 g von 500 g, bleibt Vorrat“). „Mengen neu berechnen“ berücksichtigt geänderte Portionen und ausgelassene Rezepte.
- [x] Tests: Ohne Haken bleibt ein Artikel bei jeder Menge Vorrat; mit Haken bleibt er bei genau 500 g Vorrat und kommt darüber auf die Liste; Summe aus zwei Rezepten; geplante Portionen; kg, EL und ml; Zeile ohne Grammzahl; Stichwort, das nicht mehr auf der Vorratsliste steht; Senden Rezept für Rezept ergibt in Bring die ganze Menge; Fortschritt zählt die Artikel mit; geänderte Grenze; Benutzer ohne Admin-Rechte kommt nicht auf die Auswahl.

**Umgesetzt in 0.7.13 (2026-12-26):** Seite `/settings/pantry` (`settings_pantry.html`), Optionen `pantry_buy_keywords` und `pantry_max_grams`, in `modules/shopping/service.py` `BulkRule` (Regel), `BulkCheck` (Vergleich) und `ShoppingItem.from_pantry`. Tests in `tests/test_shopping_bulk.py`. Ergänzungen zum Plan:

- Treffen mehrere Stichwörter zu, zählt das längste: Ist nur „zucker“ angehakt und steht „puderzucker“ auch auf der Vorratsliste, bleibt Puderzucker Vorrat.
- Gerechnet wird je Artikel, nicht je Stichwort: 300 g Weizenmehl und 300 g Dinkelmehl sind zwei Artikel unter der Grenze.
- Die Summe wird auf ganze Gramm gerundet. Zeilen ohne Grammzahl nennt der Vergleich als „dazu Angaben ohne Grammzahl“.
- Grenze: 1 bis 10000 g. Bestehende Installationen brauchen nichts nachzutragen.
- Bekannte Grenze: Schlägt das Senden bei einem Rezept fehl, zählt beim nächsten Mal nur noch dessen Menge. Liegt sie unter der Grenze, bleibt der Rest beim Vorrat; der Vergleich auf der Prüfseite zeigt das.

### E3: Nur die benötigte Menge in Bring (0.7.11)

Wunsch von Fabian (2026-12-26), Entscheidung 18, Befund B7. Hängt nicht von E1 und E2 ab und kann vor ihnen kommen.

- [x] `ShoppingItem.description` in `modules/shopping/service.py` enthält nur noch die Mengen und ggf. „optional“, kein Produkt mehr. Das gilt damit auch für die Seite „Einkaufsliste“ und „Als Text“.
- [x] `ShoppingItem.products` und `_product` entfallen, soweit sie danach niemand mehr braucht.
- [x] Alte Einträge in Bring: Ergänzt ein Rezept einen Eintrag, der noch ein Produkt nennt („200 g · ja! Tomatenmark 200g“), werden die Mengen addiert und das Produkt fällt weg („300 g“). Einträge, die kein Rezept mehr ergänzt, bleiben, wie sie sind. Von Hand geänderte Angaben werden weiter nur ergänzt, nie gekürzt.
- [x] Ohne Grundzutat bleibt der Produktname ohne Packungsgröße der Artikelname, wie bisher.
- [x] Tests: Artikel mit Standardprodukt zeigt nur die Menge; alter Eintrag mit Produkt wird bereinigt; Angabe von Hand bleibt; „optional“ bleibt. Die Erwartungen in `test_merge_description` und `test_base_ingredient_names_the_item_and_product_goes_to_details` anpassen.

**Umgesetzt in 0.7.11 (2026-12-26):** `ShoppingItem.products` und `_product` sind entfernt, `merge_description` behält nur Mengen und „optional“. Ergänzung zum Plan: Beim Ergänzen fällt alles weg, was nach „ · “ steht (außer „optional“). Dieses Trennzeichen setzt Tellerplan selbst; ein von Hand so angehängter Text ginge dabei mit verloren. Ergänzungen ohne „ · “ bleiben. `DOCS.md` ist angepasst. 1161 Tests grün.

### Q1: Falsche Nährwerte durch Eingaben und Import (0.7.14)

Aus der Code-Untersuchung vom 2026-12-26, Befunde B9 bis B14, Entscheidung 19.

- [x] Zeilenparser: Einheit direkt an der Zahl („200g Brokkoli“), aber nur bei einer bekannten Einheit mit Namen dahinter. „7up“ und „5er-Pack Eier“ bleiben Namen.
- [x] Zeilenparser: gemischte Brüche mit Schrägstrich („1 1/2 TL“); ein Nenner 0 ist keine Zahl mehr und bricht den Import nicht ab.
- [x] Import von Lebensmitteln: Negative Nährwerte werden mit Grund übersprungen, `NaN`, `Infinity` und `true` gelten als fehlend. Aus der Packung „0 g“ entsteht keine Einheit.
- [x] Einheit am Lebensmittel und Menge im Tagebuch müssen größer als 0 sein, überall mit derselben Prüfung (`required_grams` und `required_amount` in `web/forms.py`).
- [x] Tests in `test_line_parser.py`, `test_food_import.py` und `test_pages.py`.
- [ ] Auf dem Pi den Bestand prüfen (Test auf dem Pi, Punkt 13).

**Umgesetzt in 0.7.14 (2026-12-26).** 1251 Tests grün. Schon gespeicherte Zeilen, Einheiten und Einträge ändern sich nicht: Ein erneuter Import lässt vorhandene Zutaten stehen.

### Q2: Zugriff über Ingress (0.7.15)

Befunde B15 und B16, beide in `security.py`.

- [x] CSRF-Schutz: Die Ausnahme für die JSON-API darf den Ingress-Präfix `/api/hassio_ingress/…` nicht treffen. Tests in `test_same_origin.py` zusätzlich mit der Kopfzeile `X-Ingress-Path`.
- [x] JSON-API und `/api/docs` auf dem Ingress-Port sperren; `test_ingress_serves_api_without_token` umkehren. Die Oberfläche nutzt die API nicht.
- [ ] Auf dem Pi: Speichern über Ingress und in der Vollbild-App geht weiter (Test auf dem Pi, Punkt 15).

**Umgesetzt in 0.7.15 (2026-12-26).** `_is_api_request` in `security.py` prüft den Pfad ohne den Ingress-Präfix. Im Add-on antwortet die API über Ingress mit 403; lokal ohne Supervisor bleibt sie auf Port 8000 offen, damit `/api/docs` im Browser geht. Im Quellcode von Home Assistant und Supervisor nachgesehen: Home Assistant setzt `X-Forwarded-Host` bei jeder Anfrage über Ingress, der Supervisor reicht ihn und `Origin` unverändert weiter. 1270 Tests grün.

### Q4: Speichern über Ingress (0.7.16)

Befund B23, in `security.py`. Gefunden beim Pi-Test von 0.7.15 (Punkt 15, „Normales Speichern“).

- [x] Herkunft zuerst über `Sec-Fetch-Site` prüfen: `same-origin` und `none` erlaubt, alles andere abgelehnt. Ohne diese Kopfzeile (ältere Browser) gilt die bisherige Prüfung über `Origin` und `Referer`.
- [x] Jede Ablehnung steht im Protokoll, auch die wegen `Origin: null`.
- [x] Tests in `test_same_origin.py` mit der Anfrage, wie der Browser sie über Ingress schickt (`Origin: null`, `Sec-Fetch-Site: same-origin`, `X-Ingress-Path`).
- [x] Auf dem Pi: Pi-Test 0.7.15 mit 0.7.16 wiederholt (2026-12-28): nicht bestanden, Befund B25, weiter in Q5.

**Umgesetzt in 0.7.16 (2026-12-28).** Die JSON-API bleibt über Ingress gesperrt (B16), und eine fremde Seite wird über Ingress weiter abgelehnt (B15): Der Browser schickt dann `Sec-Fetch-Site: cross-site`.

### Q5: Speichern über Ingress ohne HTTPS (0.7.17)

Befund B25, in `security.py`. Gefunden beim zweiten Lauf des Pi-Tests von 0.7.15 mit 0.7.16 (Löschen auf „Heute“). Im Protokoll stand „von null, erwartet 192.168.178.71:8123“: Der Browser hatte kein `Sec-Fetch-Site` geschickt.

- [x] `Origin: null` ist erlaubt, wenn die Anfrage nachweislich über Ingress kommt: Ingress-Port, Absender `172.30.32.2` und `X-Ingress-Path`. `PortAccessMiddleware` setzt dafür eine Markierung im Scope, `SameOriginMiddleware` liest nur sie.
- [x] Auf Port 8099 und von jeder anderen Adresse bleibt `Origin: null` abgelehnt, auch mit selbst gesetzter `X-Ingress-Path`.
- [x] `Sec-Fetch-Site` zählt weiter zuerst (bei HTTPS), eine fremde Seite mit echtem `Origin` wird weiter abgelehnt.
- [x] Tests in `test_same_origin.py`: `Origin: null` vom Ingress-Proxy erlaubt, von einer anderen Adresse und auf Port 8099 abgelehnt.
- [x] Auf dem Pi (2026-12-28, 0.7.17): Löschen auf „Heute“ über die Seitenleiste geht. Die übrigen Punkte unter [[#ToDo Pi-Test 0.7.15 (Q2)]] stehen noch aus.

**Umgesetzt in 0.7.17 (2026-12-28).** Entscheidung 2026-12-28: Über Ingress schützt das Ingress-Cookie von Home Assistant (`SameSite=Strict`), eine fremde Seite schickt es nicht mit. Offen bleibt ein anderer Dienst unter derselben Adresse (gleiche Site, anderer Port): Er könnte ein Formular mit `Origin: null` schicken. Ein eigenes CSRF-Token in jedem Formular würde das schließen, ist aber deutlich mehr Umbau; vorerst nicht geplant.

### I1: „Direkt im Regal“ in der Übersicht eingeklappt (0.7.17)

Befund B24 (Wunsch 2026-12-28, nach dem Einspielen von R03 und R04).

- [x] In der Keller-Übersicht ist „Direkt im Regal“ eine aufklappbare Karte wie die Kisten (K31), standardmäßig eingeklappt. Im Kopf steht, wie viele Objekte und Stück es sind, Unterboxen mitgezählt.
- [x] `keller.js` merkt sich auch diese Karten für den Tab, damit „Zurück“ den Stand wiederherstellt.
- [x] Die Regalansicht (`/keller/regal/<id>`) zeigt die Liste weiter offen, so wie eine einzeln gewählte Kiste.
- [x] Test in `test_inventory_views.py`.
- [x] Auf dem Pi (2026-12-28, 0.7.17): R03 und R04 sind in der Übersicht eingeklappt, der Tab ist deutlich aufgeräumter.

**Umgesetzt in 0.7.17 (2026-12-28).** Die ganze Regalgruppe samt Kisten bleibt eine Überschrift: Sonst müsste man zwei Ebenen aufklappen, um eine Kiste zu sehen.

### Q3: Fotos blockieren die App nicht (geplant als 0.7.18)

Befund B17.

- [ ] Verkleinern des Fotos in einem Thread statt im Event-Loop (`web/pages/inventory_edit.py`).

### D1: Doku (0.7.x)

- [x] [[Architektur]]: Regel 2, Importer, Kochschritte (nur setzen, wenn leer), Quellen in der Systemübersicht. Den offenen Punkt „Kochschritte von Cookidoo“ abhaken.
- [x] `DOCS.md`: Springform umrechnen und `default_springform_cm`; Import per Link; Hilfsskript mit Aufruf in der HA-Instanz (Shell im Container, Befehl, `--dry-run`, `--limit`).
- [x] `CLAUDE.md`: Regel 2, Struktur (neue Dateien unter `modules/importers` und `scripts/`) und den Befehl fürs Hilfsskript unter „Befehle“.
- [x] [[Cookidoo-Sync]] bzw. [[Cookidoo-API-Architektur]]: Die Rezeptseite liefert jetzt auch Schritte.
- [x] Prüfung vor dem Senden an Bring (E1), Vorrat ab großer Menge (E2) und Angaben ohne Produkt (E3): `DOCS.md` sowie in [[Architektur]] der Ablauf der Einkaufsliste und die Seitentabelle.

**Erledigt am 2026-12-26.** `DOCS.md` und die meisten Punkte waren schon mit den einzelnen Schritten entstanden; ergänzt wurden der Import per Link, die Projektstruktur und der Stand des Hilfsskripts in [[Architektur]], die Kochschritte in [[Cookidoo-Sync]] und [[Cookidoo-API-Architektur]] sowie der Stand in [[Start]].

## Test auf dem Pi

1. Vor dem Lauf eine HA-Sicherung anlegen.
2. In der HA-Instanz eine Shell im Add-on-Container öffnen, dann `python -m scripts.fetch_cookidoo_steps --dry-run`: Die Liste der Rezepte ohne Schritte stimmt.
3. Probelauf mit `--limit 3`, danach der volle Lauf: Die Zusammenfassung stimmt. Stichproben auf der Kochen-Seite: Die Schritte sind vollständig und lesbar, Abschnitte und Thermomix-Angaben sind erkennbar.
4. Ein Rezept mit von Hand überarbeiteten Schritten ist danach unverändert, ebenso Zutaten und Portionen. Die Tageswerte vergangener Tage sind unverändert.
5. Ein zweiter Lauf meldet nichts mehr zu tun (außer Rezepten, deren Seite keine Schritte hat).
6. ✓ **Bestanden 2026-12-26.** (mit „Pizzateig“) Ein neues Rezept über „⇄ Cookidoo“ in den Plan holen: Der gefüllte Platzhalter hat seine Schritte.
7. ✓ **Bestanden 2026-12-26.** „Vorspeise“ in `recipe_categories` der Add-on-Konfiguration ergänzen und prüfen, dass `hidden_recipe_categories` sie enthält. Danach steht sie in der Auswahl der Rezeptkategorie. Auf der Rezeptseite fehlt eine Vorspeise unter „Alle“ und „★ Favoriten“ und erscheint mit dem Chip „Vorspeise“ oder über die Suche.
8. ✓ **Bestanden 2026-12-26.** Schon mit 0.7.5: An einem eigenen Kuchen unter „Bearbeiten“ eine Springform von 26 cm eintragen, auf der Rezeptseite „Umrechnen“ öffnen, Faktor und Portionen in der Vorschau prüfen, umrechnen. Mengen und Portionen sind größer, kcal pro Portion gleich, ein eingetragener Tag davor unverändert; die Kochen-Seite zeigt den Hinweis. Danach mit C1: Einen Chefkoch-Kuchen mit 26er Springform importieren: Die Form wird erkannt, „Auf 28 cm umrechnen“ skaliert Mengen und Portionen, die Kochen-Seite zeigt den Hinweis. Die Kategorie ist „Dessert“.
9. ✓ **Bestanden 2026-12-26.** (Import beider Quellen, Vorhandenes wird nicht doppelt angelegt) Schon mit 0.7.6: Unter Einstellungen → Importieren → „Rezepte von Chefkoch“ eine kleine Liste aus dem eigenen Kochbuch einfügen (Links und eine nackte ID, ein Plus-Rezept, eine Zeile Unsinn). Ergebnis: neue Rezepte verlinkt, Plus übersprungen, Unsinn als „nicht erkannt“; ein zweiter Lauf meldet alle als „schon vorhanden“. Je ein Rezept von Chefkoch (Hauptspeise, Salat als Beilage, Getränk) und von Einfach Backen per Link importieren, die Kategorien prüfen, Zutaten zuordnen und auf der Kochen-Seite ansehen. Die Schritte von Hand ändern, den Link noch einmal einfügen: Es öffnet sich das vorhandene Rezept, die geänderten Schritte bleiben.
9a. ✓ **Bestanden 2026-12-26.** Mit 0.7.7: `ml` mit `grams: 1` unter `standard_units` in der Add-on-Konfiguration ergänzen. Danach zeigen Chefkoch-Rezepte bei ml-Zeilen „Standard 1 ml = 1 g“ statt „Grammzahl fehlt“, und „0,5 Liter Vollmilch“ im Bananenshake wird gerechnet (500 g, mit ml-Angabe an der Milch 515 g).
9b. ✓ **Bestanden 2026-12-24.** Mit 0.7.8 (BLS nur noch Zutaten, Migration 0023): Die Lebensmittel-Suche findet „Tomatenmark“ und „Reis“, aber kein „Nasi Goreng“ und keinen „Marmorkuchen“ aus BLS mehr. Vorhandene Rezepte und Tagebuchtage zeigen dieselben Nährwerte wie vorher.
10. ✓ **Bestanden 2026-12-26.** Mit 0.7.12 (E1): Im Plan „🛒 Einkaufsliste“ antippen: Es wird noch nichts gesendet. Bei einem Rezept die Portionen ändern, ein anderes auslassen, dann bestätigen. In Bring stimmen die Mengen, das ausgelassene Rezept fehlt dort und steht beim nächsten Öffnen wieder zur Auswahl. Der Plan zeigt die geänderten Portionen.
11. ✓ **Bestanden 2026-12-26.** Mit 0.7.13 (E2): In den Einstellungen Mehl für große Mengen anhaken, Wasser nicht. Rezepte mit zusammen mehr als 500 g Mehl einplanen: Mehl steht gekennzeichnet auf der Liste und mit der ganzen Menge in Bring. Portionen so weit senken, dass es höchstens 500 g sind: Mehl steht wieder beim Vorrat. Wasser bleibt bei jeder Menge beim Vorrat.
12. ✓ **Bestanden 2026-12-26.** Mit 0.7.11 (E3 und B8): Ein Rezept senden, dessen Zutat ein Standardprodukt hat (z. B. Tomatenmark): In Bring steht nur die Menge aus dem Rezept, kein Produkt und keine Packungsgröße. Im Rezept eine Zutat mit „2 dosen“ eintragen, deren Lebensmittel „Dose“ kennt: Sie wird gerechnet und als „2 Dosen“ angezeigt.
13. Mit 0.7.14 (Q1): Bestand prüfen. Der Befehl liest nur und listet Zutatenzeilen, deren Menge verloren ging, Einheiten mit 0 g, negative Nährwerte und Tagebucheinträge mit Menge 0. Treffer in der App von Hand berichtigen (Zutatenzeile: Name, Menge und Einheit).

    ```bash
    docker exec -i app_<hash>_tellerplan python - <<'EOF'
    import sqlite3
    db = sqlite3.connect("file:/data/app.db?mode=ro", uri=True)
    checks = {
        "Zutat ohne Menge": """SELECT r.title, i.raw_text FROM recipe_ingredient i
            JOIN recipe r ON r.id = i.recipe_id
            WHERE (i.quantity IS NULL AND i.raw_text GLOB '[0-9]*')
               OR i.name GLOB '[0-9]*/[0-9]*'""",
        "Einheit mit 0 g": """SELECT f.name, u.name FROM food_unit u
            JOIN food f ON f.id = u.food_id WHERE u.grams <= 0""",
        "Negative Nährwerte": """SELECT name, kcal FROM food
            WHERE min(kcal, protein_g, fat_g, carbs_g, ifnull(fiber_g, 0),
                      ifnull(sugar_g, 0), ifnull(salt_g, 0)) < 0""",
        "Tagebuch mit Menge 0": "SELECT day, label FROM diary_entry WHERE quantity = 0",
    }
    for title, sql in checks.items():
        rows = db.execute(sql).fetchall()
        print(f"{title}: {len(rows)}")
        for row in rows:
            print("  ", *row, sep=" | ")
    EOF
    ```
14. Mit 0.7.14 (Q1): An einem Lebensmittel eine Einheit mit 0 g anlegen und auf „Heute“ ein Lebensmittel mit Menge 0 eintragen: Beides wird mit Hinweis abgelehnt.
15. Mit 0.7.15 (Q2): Zugriff über Ingress, Ablauf unter [[#ToDo Pi-Test 0.7.15 (Q2)]].

### ToDo Pi-Test 0.7.15 (Q2)

Offen seit 2026-12-26, Fabian testet später. Muss vor dem Abschluss von 0.8.0 bestanden sein, zusammen mit den Punkten 13 und 14.

Vorher eine HA-Sicherung anlegen und auf 0.7.15 aktualisieren. Wird Home Assistant unter einer anderen Adresse geöffnet (IP, HTTPS), diese überall einsetzen. Token und Cookie-Wert nirgends eintragen oder weitergeben.

**Erster Lauf 2026-12-28 mit 0.7.15: nicht bestanden.** Über die Seitenleiste lehnte jedes Formular mit „Anfrage von einer fremden Seite abgelehnt“ ab (Kellerinventar einspielen, „Heute“), ohne Zeile im Protokoll. Auf Port 8099 klappte das Einspielen. Ursache und Behebung: B23, Schritt Q4 (0.7.16). Die Punkte unten mit 0.7.16 wiederholen.

**Zweiter Lauf 2026-12-28 mit 0.7.16: nicht bestanden.** Löschen auf „Heute“ über die Seitenleiste wieder abgelehnt, diesmal mit Zeile im Protokoll („von null, erwartet 192.168.178.71:8123“). `Sec-Fetch-Site` schickt der Browser nur an HTTPS-Adressen. Ursache und Behebung: B25, Schritt Q5 (0.7.17). Die Punkte unten mit 0.7.17 wiederholen.

**Dritter Lauf 2026-12-28 mit 0.7.17: Speichern über die Seitenleiste geht** (Löschen auf „Heute“). Die übrigen Punkte unten noch durchgehen.

- [ ] **Normales Speichern (am wichtigsten):** Über die Seitenleiste von Home Assistant auf „Heute“ etwas eintragen und wieder löschen, dann eine Einstellung speichern. Beides in der Vollbild-App auf dem iPhone wiederholen. Erwartet: klappt wie bisher. Kommt „Anfrage von einer fremden Seite abgelehnt“, steht der erwartete Host im Protokoll des Add-ons („Schreibende Anfrage abgelehnt …“).
- [ ] **API über Ingress gesperrt:** Tellerplan am PC über die Seitenleiste öffnen, mit F12 unter „Netzwerk“ die Adresse einer Anfrage kopieren (`http://homeassistant.local:8123/api/hassio_ingress/<token>/`) und im selben Browser mit angehängtem `api/v1/recipes` öffnen. Erwartet: „Die API gibt es nur auf Port 8099 mit Token“.
- [ ] **API auf Port 8099 geht weiter** (Git Bash). Erwartet: zuerst 401, dann 200 mit `"status":"ok"`; ohne eingestellten `api_token` beide Male 503.

    ```bash
    curl -i http://homeassistant.local:8099/api/v1/health
    curl -i -H "Authorization: Bearer <api_token>" http://homeassistant.local:8099/api/v1/health
    ```

- [ ] **Fremde Seite wird abgelehnt (optional):** Den Wert des Cookies `ingress_session` aus den Entwicklertools nehmen und Tellerplan im Browser offen lassen, damit die Sitzung gültig bleibt. Erwartet: zuerst 403 „Anfrage von einer fremden Seite abgelehnt“, dann 404. Die Seite gibt es absichtlich nicht, der Test ändert also nichts. Bei 401 ist das Cookie abgelaufen oder falsch kopiert.

    ```bash
    BASIS="http://homeassistant.local:8123/api/hassio_ingress/<token>"
    SITZUNG="<Wert von ingress_session>"
    # fremde Seite
    curl -i -X POST -b "ingress_session=$SITZUNG" -H "Origin: https://boese.example" "$BASIS/gibt-es-nicht"
    # eigene Seite
    curl -i -X POST -b "ingress_session=$SITZUNG" -H "Origin: http://homeassistant.local:8123" "$BASIS/gibt-es-nicht"
    ```

## Offene Fragen

- `tools/cookidoo_fetch.py` kann keine Schritte liefern, weil die öffentliche Seite keine enthält (K1). Nach einem Neuimport der Sammlung holt das Hilfsskript sie nach. Damit ist die Frage erledigt.
- ~~Nutzungsbedingungen von Chefkoch und Einfach Backen zum Abruf einzelner Rezepte für den eigenen Gebrauch lesen.~~ Erledigt 2026-12-24: Fabian hat die AGB beider Seiten gelesen und keinen Hinweis gefunden, dass lokale Kopien oder automatisierte Abrufe verboten sind. Es bleibt beim Abruf einzelner Rezepte für den eigenen Haushalt, gedrosselt.
- Teilen-Menü per Kurzbefehl: erst mit 0.10.0 (Zugriff von außen) nützlich, bleibt dort.

## Befunde

Neue Befunde nach dem Release von 0.7.0 kommen hierher (Regel 1 im [[Versionsplan#Regel für Befunde]]).

- **B1 (2026-12-22, beim Bau von C1, behoben in 0.7.6):** Ein erneuter Import setzte die Standardportionen auf die der Quelle zurück, auch bei einem auf eine andere Springform umgerechneten Rezept (S1). Die Mengen blieben umgerechnet, die kcal pro Portion stimmten dann nicht mehr. Jetzt behält ein umgerechnetes Rezept (`springform_source_cm` gesetzt) seine Portionen; Test `test_reimport_keeps_servings_of_rescaled_recipe`.
- **B2 (2026-12-22, CI):** pip-audit meldet für Pillow 13.0.0 die Lücke GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940, veröffentlicht 2026-12-22): Ganzzahl-Division und Modulo in `ImageMath` können bei `INT32_MIN / -1` abstürzen. Eine korrigierte Version gibt es noch nicht. Die App nutzt `ImageMath` nicht (nur `Image` und `ImageOps` in `modules/inventory/photos.py`), die Lücke ist also nicht erreichbar. Deshalb ist sie in `ci.yml` vorerst mit `--ignore-vuln` ausgenommen. **Entschieden am 2026-12-26 (Fabian):** Wir leben vorerst mit der Lücke, der Befund wandert nach 0.9.0 und blockiert 0.8.0 nicht. Vor jedem Minor-Release, auch vor 0.8.0, wird geprüft, ob das Update möglich oder nötig ist: [[Versionsplan#Vor jedem Minor-Release prüfen]].
- **B3 (2026-12-22, Pi-Test von 0.7.6, behoben in 0.7.7):** Nach dem Chefkoch-Import meldeten viele Zeilen „Grammzahl für ‚ml‘ fehlt“. Ursache: „ml“ rechnet nur mit einer Dichte am Lebensmittel (`food_unit` „ml“); BLS-Lebensmittel haben keine, nur REWE-Produkte pro 100 ml bekommen sie beim Import. Cookidoo gibt Flüssigkeiten fast immer in Gramm an, darum fiel es erst mit Chefkoch auf. Dazu ein echter Fehler: „l“ wurde nicht über „ml“ gerechnet, „0,5 l Milch“ blieb auch mit ml-Angabe offen. Behoben (entschieden von Fabian): `to_grams` rechnet „l“ ohne eigene Angabe als 1000 „ml“ (`DERIVED_UNITS` in `modules/nutrition/service.py`), und `standard_units` hat die neue Vorgabe **1 ml = 1 g**. Eine eigene Angabe am Lebensmittel geht vor (Öl 0,92, Honig 1,4). Bestehende Installationen behalten ihre Optionen: Auf dem Pi `ml` mit `grams: 1` einmal unter `standard_units` ergänzen. Tests in `test_nutrition.py`.
- **B4 (2026-12-24, beim Bau von C2, behoben in 0.7.9):** Antworten von Chefkoch und die Rezeptseiten von Cookidoo konnten abgeschnitten ankommen: `content.read(n)` von aiohttp liefert nur, was gerade da ist (Probe bei Einfach Backen: 51 KB von 892 KB). Kleine Antworten kommen meist in einem Stück, darum fiel es nicht auf; möglich waren vereinzelte Meldungen „unlesbar“. Jetzt liest `read_limited` in `http_body.py` bis zum Ende, mit derselben Größengrenze. Die Attrappen in den Tests liefern jetzt ebenfalls Stücke.
- **B5 (2026-12-24, Test von C2, behoben in 0.7.10):** `mooskuchen` und `donauwelle` meldeten „nicht gefunden (404)“, obwohl es `mooskuchen` gibt und `donauwelle` auf `klassische-donauwelle-mit-pudding` umleitet. Einfach Backen antwortete zeitweise auf jeden Link, der nicht im Cloudflare-Cache lag, mit 404 und einer leeren Seite; aus dem Cache kam dasselbe Rezept richtig. Warum, ist von außen nicht zu sehen. Der Import meldet jetzt „liefert die Seite gerade nicht“ und lässt den Link im Feld stehen. „Nicht gefunden“ gilt nur noch mit der echten Fehlerseite („Seite wurde nicht gefunden“). Kein automatischer Neuversuch: Mehrere Abrufe kurz nacheinander brachten nichts.
- **B6 (2026-12-26, bei der Planung von E1 im Code gelesen, behoben in 0.7.12):** Das Senden an Bring markiert auch Platzhalter ohne Zutaten als gesendet (`send_shopping_list` in `modules/shopping/service.py`). Wird der Platzhalter später gefüllt, fehlen seine Zutaten in Bring, ohne dass etwas darauf hinweist. Betrifft nur Rezepte, die beim Abgleich nicht gleich geladen werden konnten. Jetzt zeigt die Prüfung Platzhalter an und sendet sie nie; ein Test stellt den Fall nach.
- **B7 (2026-12-26, Alltag, behoben in 0.7.11):** Die Details in Bring nennen neben der benötigten Menge auch das Standardprodukt mit seiner Packungsgröße („200 g · ja! Tomatenmark 200g“, seit 0.5.4 wegen K20). Beim Einkaufen ist unklar, welche Menge gilt. Jetzt steht dort nur noch die benötigte Menge.
- **B8 (2026-12-26, Alltag, behoben in 0.7.11):** Von Hand eingetragen galten „Dose“ und „Dosen“ als verschiedene Einheiten: Bei „2 Dosen“ fehlte die Grammzahl, obwohl „Dose“ am Lebensmittel gepflegt war. Der Zeilenparser und die Einkaufsliste kannten beide schon (K10). Jetzt nutzen auch das Rezeptformular, die Einheiten am Lebensmittel, die Nährwertrechnung und „Zuordnen“ dasselbe Verzeichnis (`canonical_unit` in `modules/foods/units.py`). Das gilt für alle Schreibweisen darin (z. B. „Scheiben“, „Packungen“, „Esslöffel“) und auch für schon gespeicherte Zeilen. Gespeichert wird die Einzahl, angezeigt „2 Dosen“. Keine Migration. Tests in `test_units.py`.

**Code-Untersuchung (2026-12-26):** Ein KI-Agent hat den Stand 0.7.12 untersucht, die Leitbefunde sind danach am Code von 0.7.13 nachgeprüft. In Klammern steht die Kennung aus dem Bericht.

- **B9 (M-9, behoben in Q1):** „200g Brokkoli“ verlor die Menge. Die Zutat galt als „nach Bedarf“ und fehlte ohne Hinweis in den Nährwerten.
- **B10 (bei der Nachprüfung gefunden, behoben in Q1):** „1 1/2 TL Salz“ wurde zu 1 Stück „1/2 TL Salz“.
- **B11 (M-8, behoben in Q1):** Eine Zeile mit „0/0“ brach den ganzen Import mit einem Fehler ab.
- **B12 (M-10, behoben in Q1):** Der Import von Lebensmitteln nahm negative Nährwerte an; `NaN` endete in einem Datenbankfehler.
- **B13 (M-11, behoben in Q1):** Am Lebensmittel ließ sich eine Einheit mit 0 g anlegen, die Zutat zählte dann als vollständig mit 0 kcal. Auch die Packung „0 g“ aus einer Datei legte eine solche Einheit an.
- **B14 (M-12, behoben in Q1):** Auf „Heute“ ließ sich ein Lebensmittel mit Menge 0 eintragen.
- **B15 (bei der Nachprüfung gefunden, behoben in Q2):** Der CSRF-Schutz (C-H) wirkte über Ingress nicht. `PortAccessMiddleware` ergänzt den Pfad um `/api/hassio_ingress/…`, und `SameOriginMiddleware` nimmt alles unter `/api/` aus. Mit `X-Ingress-Path` ging eine Anfrage mit fremdem `Origin` durch (303 statt 403). Auf Port 8099 wirkt der Schutz. Das Risiko war klein, weil Home Assistant sein Ingress-Cookie mit `SameSite=Strict` setzt (im Quellcode nachgesehen).
- **B16 (H-1, behoben in Q2):** Über Ingress antwortete die JSON-API ohne Token und ohne Prüfung von `allowed_users`. Lesbar waren nur die Rezeptliste und der Status, kein Tagebuch. Darum niedriger eingestuft als im Bericht.
- **B23 (2026-12-28, Pi-Test von 0.7.15, behoben in 0.7.16, Q4):** Seit 0.7.15 lehnte Tellerplan über Ingress jedes normale Formular ab („Anfrage von einer fremden Seite abgelehnt“), z. B. auf „Heute“ und beim Einspielen des Kellerinventars. Speichern über HTMX und die Vollbild-App auf Port 8099 gingen weiter. Ursache: Home Assistant gibt jeder Antwort `Referrer-Policy: no-referrer` mit (`homeassistant/components/http/headers.py`), auch den Seiten über Ingress. Bei einem Formular schickt der Browser dann `Origin: null` und keinen `Referer`. Die Prüfung aus B15 lehnte `null` ab, und zwar ohne Zeile im Protokoll. Bei der Umsetzung von Q2 war nur `X-Forwarded-Host` nachgesehen worden, und die Tests setzten `Origin` von Hand. Jetzt zählt zuerst `Sec-Fetch-Site`.
- **B25 (2026-12-28, Pi-Test von 0.7.15 mit 0.7.16, behoben in 0.7.17, Q5):** Auch mit 0.7.16 lehnte Tellerplan über Ingress jedes normale Formular ab. Die Behebung von B23 setzte auf `Sec-Fetch-Site`, die der Browser aber nur an sichere Adressen (HTTPS, `localhost`) schickt; Home Assistant läuft hier über `http://192.168.178.71:8123`. Die Tests setzten die Kopfzeile von Hand. Jetzt ist `Origin: null` erlaubt, wenn die Anfrage nachweislich vom Ingress-Proxy kommt.
- **B24 (2026-12-28, Alltag, behoben in 0.7.17, I1):** In der Keller-Übersicht ließ sich nur eine Kiste einklappen, nicht das, was direkt im Regal steht. Regale kamen mit 0.7.0, nach dem Einklappen der Kisten (K31, 0.6.3), und waren nur als Überschrift geplant. Seit R03 und R04 mit gut 45 Flaschen und Kartons ohne Kiste eingespielt sind, war die Übersicht lang und die Kisten standen weit unten.
- **B17 (M-4, offen, Q3):** Beim Hochladen eines Fotos im Keller läuft das Verkleinern im Event-Loop; so lange antwortet Tellerplan auf beiden Ports nicht.

Nach 0.9.0 und 0.10.0 verschoben (Entscheidung 19): B18 bis B22, siehe [[Versionsplan]].

Mit der Doku erledigt (2026-12-26): Regel 5 meint die Seite „Heute“, Nachtragen ist gewollt (H-2). Regel 7 nennt jetzt auch direkte Importe weiter links stehender Module (M-15). `DOCS.md` beschreibt das Wiederherstellen (M-3); der Abbruch bei fehlgeschlagener Sicherung ist gewollt.

Geschlossen ohne Änderung (2026-12-26):

- **M-6** (eindeutiger Index in Migration 0010): Die laufende Installation ist über 0010 hinaus, bei einer neuen ist die Tabelle leer.
- **M-7** (indirekte Pakete direkt importiert): Alle Versionen sind in `constraints.txt` festgeschrieben, ein Bruch fiele beim Anheben in der CI auf.
- **M-14** (Plan-Eintrag eines anderen Tages): „Eingetragen“ zählt nur Einträge desselben Tages, ein falscher Tag wird nicht markiert.
- **LOW-5** (ZIP-Bombe): `zipfile` liest je Datei höchstens die angegebene Größe.
