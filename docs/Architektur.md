# Tellerplan – Architektur

Stand: 2026-10-24

## Ziel und Leitentscheidungen

Tellerplan ist eine selbst gehostete App, die Kalorienzählen und Rezeptverwaltung mit Wochenplan vereint: ein GitHub-Repo `tellerplan-ha`, ein Home-Assistant-Add-on mit Slug `tellerplan`, eine SQLite-Datenbank.

| Entscheidung          | Festlegung                                                                                              | Begründung                                                             |
| --------------------- | ------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| Repo-Schnitt          | Ein Repo, eine App, innen nach Modulen getrennt                                                         | Rezepte, Plan und Tagebuch teilen dieselben Lebensmittel und Nährwerte |
| Maßgebliche Nährwerte | Immer aus der eigenen Lebensmitteldatenbank berechnet                                                   | Zutaten werden manuell präzisiert (z. B. welche Sahne)                 |
| Quell-Nährwerte       | Werden beim Import **nicht** übernommen                                                                 | Keine zweite Wahrheit, keine Abweichungen zu pflegen                   |
| Rolle des Imports     | Liefert nur Titel, Portionen, Link und rohe Zutatenliste                                                | Rezepte sind jederzeit editierbar und werden schrittweise gematcht     |
| Portionen             | Rezept hat Standardportionen; der Plan hat eigene Portionen (Vorgabe: Standard); das Tagebuch zählt nur die gegessenen | Planung und Verzehr sind getrennte Fragen                              |
| Historie              | Tagebucheinträge speichern einen Nährwert-Snapshot                                                      | Spätere Rezeptänderungen verändern keine vergangenen Tage              |
| Eintragen             | Nur auf der Seite „Heute“; der Plan kennt keine Mahlzeiten                                              | Ein Ort für das, was wirklich gegessen wurde                           |
| Cookidoo-Planung      | Abgleich des Plans mit „Meine Woche“ auf Knopfdruck, mit Vorschau (seit 0.5.0, siehe [[Cookidoo-Sync]]) | Inoffizielle Bibliothek `cookidoo-api`; Netzwerk nur in `cookidoo.py`, Prüfung in [[Cookidoo-API-Architektur]] |

## Systemüberblick

Drei Zugänge, ein Add-on auf dem Home-Assistant-Pi, eine Datenbank; das Tagebuch ist der Kern, alles andere speist es.

```
┌──────────────────┐  ┌──────────────────────┐  ┌───────────────────────────┐
│ iPhone: Web-App  │  │ iPhone: Kurzbefehle  │  │ Rechner: Skripte          │
│ Heute·Rezepte·   │  │ Cookidoo-Share →     │  │ Cookidoo-Sammlung,        │
│ Plan (HA-Leiste) │  │ Import, Gewicht      │  │ BLS-Import, Entwicklung   │
└────────┬─────────┘  └──────────┬───────────┘  └─────────────┬─────────────┘
         │ Ingress               │ HTTPS + Token              │ HTTPS + Token
┌────────▼───────────────────────▼─────────────────────────────▼────────────┐
│ Tellerplan · Home-Assistant-Add-on · FastAPI                               │
│  ┌────────────────────────────┐   ┌─────────────────────────────────────┐ │
│  │ web · Ingress              │   │ api/v1 · Port 8099                  │ │
│  │ Seiten, HTMX, Ranking-UI   │   │ JSON für UI, Kurzbefehle, Skripte   │ │
│  └─────────────┬──────────────┘   └──────────────────┬──────────────────┘ │
│        ┌───────┴─────────┬─────────────┬─────────────┴──┬─────────────┐   │
│  ┌─────▼─┐ ┌─────────┐ ┌─▼───────┐ ┌───▼──────┐ ┌───────▼─┐ ┌─────────▼┐  │
│  │ foods │ │nutrition│ │ recipes │ │importers │ │ planner │ │ diary ★  │  │
│  └───────┘ └─────────┘ └─────────┘ └──────────┘ └─────────┘ └──────────┘  │
│  shopping: Einkaufsliste aus planner + recipes, an Bring (über web)       │
│  users: Benutzer aus Home Assistant, Tagesziele je Benutzer (für diary)   │
│  ┌──────────────────────────────────────────────────────────────────────┐ │
│  │ SQLite · /data/app.db · SQLAlchemy + Alembic · in HA-Backups         │ │
│  └──────────────────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────────┘
```

Die Oberfläche läuft auf zwei Wegen: über Ingress im Rahmen von Home Assistant (ohne eigenes Login) oder als Vollbild-App direkt auf Port 8099 mit Anmeldung über Home Assistant (siehe „Vollbild-App“). Kurzbefehle und Rechner-Skripte sprechen die API auf Port 8099 unter `/api/…` mit Token an. Externe Daten (BLS, Open Food Facts, Rezeptseiten) kommen nur über `foods` und `importers` herein.

## Module und Verantwortlichkeiten

Neun Fachmodule (Abhängigkeiten siehe Regel 7 in `CLAUDE.md`) mit klaren Grenzen; nur `nutrition` rechnet Nährwerte, alle anderen fragen es. Netzwerkaufrufe (Supervisor, Cookidoo) liegen außerhalb der Fachmodule und werden hereingereicht.

| Modul | Verantwortung | Nutzt |
| --- | --- | --- |
| `foods` | Lebensmittel mit Nährwerten pro 100 g aus BLS 4.0, Open Food Facts und eigenen Einträgen; Suche; Einheiten pro Lebensmittel | – |
| `nutrition` | Menge + Einheit → Gramm → Nährwerte; Summen für Rezept, Portion, Tag | `foods` |
| `recipes` | Rezepte, Zutatenlisten, Zuordnung Zutat → Lebensmittel, Alias-Lernen, Matching-Status | `foods`, `nutrition` |
| `importers` | Quelle → Rezeptentwurf (Titel, Portionen, Link, rohe Zutatenzeilen, Kochschritte); keine Nährwerte | `recipes` |
| `planner` | Wochenplan über 1–2 Wochen: Tag → Rezepte mit geplanten Portionen (Vorgabe: Standardportionen des Rezepts) | `recipes` |
| `shopping` | Einkaufsliste aus dem Plan: Zutaten zusammenfassen, Vorratsartikel aussortieren, an Bring senden | `planner`, `recipes` |
| `diary` | Tagebuch mit vier Mahlzeiten, Tageslimit als Halbkreis, Makro-Balken; Übernahme aus dem Plan mit gegessenen Portionen; je Benutzer getrennt | `nutrition`, `recipes`, `planner`, `users` |
| `users` | Bekannte Benutzer aus Home Assistant (`app_user`), eigene Tagesziele je Benutzer mit „gültig ab“ (`goal`) | – |
| `inventory` | Kellerinventar (seit 0.6.1, [[Version-0.7.0]]): Regale, Kisten, Gegenstände und Unterboxen mit ihren Regeln | – |

Querschnitt: `settings` (zentrale Parameter aus `options.json`), `api` (JSON für UI und Kurzbefehle), `web` (Seiten und UI-Komponenten; `web/access.py` entscheidet, wer hereindarf und wer Verwalter ist), `security` (Zugriff je Port), `ha_users` (Benutzerliste von Home Assistant).

## Datenmodell

Nährwerte existieren nur an `food`, alles andere verweist darauf oder hält einen Snapshot; einzige Ausnahme sind die Vergleichswerte in `recipe_reference`, die nie gerechnet werden.

| Tabelle | Wichtige Felder | Regel |
| --- | --- | --- |
| `food` | Name, Quelle (bls / off / rewe / custom), Quell-ID (BLS-Code, Barcode, bei eigenen eine erzeugte Kennung), Barcode (eindeutig), Hersteller, Packungsgröße, Kurzname, Nährwerte pro 100 g | Einzige Stelle mit Nährwerten; ein Produkt mit Barcode gibt es nur einmal, egal aus welcher Quelle |
| `food_unit` | food_id, Einheit (EL, TL, Stück, Becher, Prise), Gramm | Umrechnung pro Lebensmittel; Dichte für ml. Ohne eigenen Eintrag gelten die Standard-Einheiten aus `standard_units` (1 EL = 15 g, 1 TL = 5 g, 1 ml = 1 g); Liter ohne eigene Angabe über ml (1 l = 1000 ml, seit 0.7.7) |
| `recipe` | Titel, Quelle, `source_url`, Quell-ID, Standardportionen, Kategorie (Auswahl aus `recipe_categories`), Tags, Favorit, Notiz, Kochschritte (ein Schritt pro Zeile), Springform in cm und Form der Quelle vor dem ersten Umrechnen (Migration 0022) | Keine Nährwertfelder. Umrechnen auf eine andere Springform (`rescale_springform`) multipliziert Mengen und Standardportionen mit (Ziel/Quelle)²; die Nährwerte pro Portion bleiben gleich |
| `recipe_ingredient` | recipe_id, Reihenfolge, Originaltext, Name („Milch“), Menge, Einheit, Grundzutat, food_id nur bei im Rezept bewusst gewähltem Produkt, optional-Flag | Gerechnet wird das gewählte Produkt, sonst das Standardprodukt der Grundzutat. Ohne Menge („Salz“): „nach Bedarf“, zählt nicht gegen die Vollständigkeit |
| `base_ingredient` | Name („Milch“, „Vollmilch“, „Kreuzkümmel“), Standardprodukt, Kennzeichen „ohne Nährwerte“; Produkte über `base_ingredient_food` (ein Produkt kann zu mehreren gehören) | Spezialisierungen sind eigene Grundzutaten, auch mit gleichem Standardprodukt |
| `ingredient_alias` | Schlüssel des Zutatennamens (z. B. „frische milch“) → Grundzutat | Beim Zuordnen gelernt, bei jedem Import sofort angewendet. Der Schlüssel ignoriert Groß/klein, ß/ss, Bindestrich/Leerzeichen und die Mehrzahl des letzten Wortes (seit Migration 0014) |
| `recipe_reference` | recipe_id, kcal, Eiweiß, Fett, KH pro Portion laut Quelle | Nur Vergleichswert zum Erkennen falscher Zuordnungen, nie gerechnet (Regel 1 und 2) |
| `plan_entry` | Datum, recipe_id, Portionen | Ohne Mahlzeit; Portionen beim Einplanen wählbar, Vorgabe sind die Standardportionen des Rezepts (Migration 0007) |
| `diary_entry` | Benutzer (HA-Benutzer-ID, seit Migration 0019; leer = von vor 0.5.12), Datum, Mahlzeit, food_id oder recipe_id, Menge + Einheit + Gramm bzw. gegessene Portionen, plan_entry_id, Bezeichnung und Nährwert-Snapshot (kcal, Eiweiß, Fett, KH; seit Migration 0017 auch Ballaststoffe, Zucker, Salz, leer = unbekannt), Vollständigkeit | Nur diese Einträge zählen für den Tag; jeder sieht nur seine eigenen |
| `goal` | Benutzer (HA-Benutzer-ID), gültig ab, kcal, Eiweiß, Fett, KH (seit Migration 0020) | Eigene Tagesziele; für einen Tag gilt der letzte Eintrag bis dahin, ohne Eintrag die Vorgabe aus den Optionen |
| `app_user` | HA-Benutzer-ID, Name, zuerst und zuletzt gesehen (seit Migration 0018) | Wird bei jedem Besuch angelegt bzw. aktualisiert; Rolle und Freigabe stehen nicht hier, sie kommen immer aus Home Assistant |
| `web_session` | Hash des Cookie-Werts, Refresh-Token, `client_id`, Benutzer-ID, Name, Admin-Recht, letzte Prüfung (Migration 0009, Benutzer seit 0018) | Sitzung der Vollbild-App; alle 30 Minuten gegen Home Assistant geprüft, auch die Rolle |
| `storage_shelf` | ID (Text, stabil, steht auf dem QR-Etikett), Kürzel (eindeutig), Name, Standort (Migration 0021) | Löschen nur, wenn keine Kisten und keine Gegenstände darin sind |
| `storage_box` | ID (Text, stabil, z. B. `k01`), Kürzel (eindeutig), Name, Standort, Regal (leer = keinem zugeordnet) | Ein Regal hat mehrere Kisten; der Inhalt hängt an der Kiste. Löschen nur, wenn leer |
| `storage_item` | ID (Text, aus dem Export oder dem Namen), Name, Anzahl (≥ 1, im Regal Packungen), Kiste oder Regal (genau eins, auch in der Datenbank geprüft), Unterbox (`parent_id`), Link (`https://`), Notiz, wichtig, prüfen, Foto, angelegt/geändert | Unterbox am selben Ort, keine Zyklen, Inhalt wandert mit; ohne Nährwerte und ohne Verbindung zu `food` (kommt mit 0.13.0) |
| `weight` *(geplant, 0.11.0)* | Datum, kg, Quelle (manuell / Health) | Per Kurzbefehl aus Apple Health |
| `import_job` *(nicht umgesetzt, Idee)* | Quelle, Eingabe (URL/ID), Status, Fehlertext | Nachvollziehbarer Massenimport; bisher nicht nötig, Importe laufen als Datei |

Abgeleitete Werte werden nicht gespeichert, sondern berechnet: Nährwerte pro Rezept und Portion, Matching-Grad eines Rezepts (z. B. 9 von 11 Zutaten zugeordnet) und Tagessummen. Ein Rezept mit offenen Zutaten lässt sich planen; beim Loggen erscheint ein Hinweis, dass der Wert unvollständig ist.

## Kernabläufe

Vier Abläufe tragen die App: Rezept anlegen, Zutaten zuordnen, planen, loggen.

**Rezept importieren**

1. Eingabe: URL, Cookidoo-ID, Kurzbefehl-Share oder eingefügter Text.
2. Importer erzeugt einen Entwurf: Titel, Standardportionen, Link, rohe Zutatenzeilen und Kochschritte (seit 0.7.1).
3. Parser zerlegt jede Zeile in Menge, Einheit und Zutat („200 g Sahne“ → 200 / g / Sahne).
4. Rezept wird gespeichert, auch wenn noch keine Zutat zugeordnet ist.

**Zutaten zuordnen (Matching)**

Festgelegt am 2026-10-25 (Grundzutaten). Drei Ebenen, damit das Rezept von „Milch“ spricht und die Rechnung ein bestimmtes Produkt nimmt:

```
Rezeptzeile   "200 ml Milch"   Name, Menge, Einheit · optional bewusst gewähltes Produkt
   ▼
Grundzutat    Milch            Standardprodukt · „ohne Nährwerte“ ja/nein · Namen, die darauf zeigen
   ▼
Produkte      Laktosefreie H-Milch 1,5 % (Berchtesgadener Land) ← Standard, weitere zur Auswahl
```

1. **Zuordnen** (Rezepte → „Zuordnen“): Jeder Zutatenname ohne Grundzutat erscheint einmal, häufigste zuerst. Man wählt eine bestehende Grundzutat oder legt eine neue an, optional gleich mit Standardprodukt, oder markiert sie als „ohne Nährwerte“ (Gewürze: zählen als vollständig mit 0 kcal, weder Produkt noch Grammzahl nötig). Der Name wird gelernt und gilt für alle Rezepte und künftigen Importe.
   - **Vorschläge** (seit 2026-10-29): Je Name stehen bis zu drei passende Grundzutaten als Knopf („→ Koriander“). Erkannt werden beschreibende Wörter vorne („frischer Koriander“), zusammengesetzte Namen in beide Richtungen („Räuchertofu“ → Tofu, „Quark“ → Magerquark) und Tippfehler. Vorschläge werden nie automatisch übernommen: „getrocknete Tomaten“ sind nährwertlich keine Tomaten. Gibt es einen Vorschlag, ist das Textfeld leer; vorbelegt mit dem eigenen Namen ist es nur ohne Vorschlag.
   - **Warum:** Die Prüfung des Live-Bestands am 2026-10-28 ergab 165 Grundzutaten mit je genau einem Namen. Das vorbelegte Feld hatte bei jedem Tipp auf „Zuordnen“ eine neue Grundzutat angelegt; so entstanden Doppel wie Zwiebel/Zwiebeln und Aubergine/Auberginen.
   - **Schreibweisen:** Der Schlüssel eines Namens ignoriert Groß/klein, ß/ss, Bindestrich/Leerzeichen und die Mehrzahl des letzten Wortes („Tomate“ = „Tomaten“, „Cheddar-Käse“ = „Cheddar Käse“). Migration 0014 hat die 8 Paare zusammengeführt, die dadurch gleich wurden (die Grundzutat mit mehr Zeilen bleibt; Zeilen mit abweichendem Standardprodukt behalten es als eigenes Produkt, damit sich keine Nährwerte ändern), und 10 offene Zeilen zugeordnet.
2. **Spezialisierungen** wie „Vollmilch“ oder „Kokosmilch“ sind eigene Grundzutaten, auch wenn sie dasselbe Standardprodukt haben wie „Milch“; so lassen sie sich später getrennt umstellen.
3. **Zusammenführen** (Seite einer Grundzutat): Sie geht in einer anderen auf; Namen, Rezeptzeilen und Produkte wandern mit, es gilt das Standardprodukt der anderen. Ähnliche Grundzutaten stehen als Vorschlag dabei. Umbenennen auf einen vorhandenen Namen wird abgelehnt mit dem Hinweis, zusammenzuführen.
4. **Standard ändern** (Seite „Grundzutaten“) wirkt sofort in allen Rezepten, ohne Zeilen umzuschreiben, weil Zeilen nur auf die Grundzutat zeigen.
5. **Ausnahme im Rezept:** Ein Klick auf eine Zeile zeigt Standard und Produkte ihrer Grundzutat; ein dort gewähltes Produkt gilt nur in diesem Rezept und bleibt, wenn sich der Standard ändert.
6. **Ohne Produkt:** Grundzutaten, die in Rezepten vorkommen, aber noch kein Standardprodukt haben, sammelt ein eigener Bereich.
7. **Einheiten:** fehlende Grammzahlen je gerechnetem Produkt und Einheit; ein Eintrag gilt überall. Für EL und TL gibt es Standardwerte (`standard_units`, Vorgabe 1 EL = 15 g, 1 TL = 5 g), festgelegt am 2026-10-28. Reihenfolge der Umrechnung: Masse (g, kg) → Einheit am Lebensmittel → Behälter als Packung → Standard-Einheit. Wird mit einem Standardwert gerechnet, trägt die Zeile im Rezept das Kennzeichen „Standard 1 EL = 15 g“; ein Tipp darauf führt zum Lebensmittel, wo „Anpassen“ einen eigenen Wert speichert. `modules/nutrition` bekommt die Standardwerte beim Start der App (`set_standard_units`).
8. **Anzeige:** Rezept und Kochansicht zeigen nur „200 ml Milch“ (ohne ergänztes „Stück“, Einheiten im Plural: „2 Prisen“). Die Zutatenliste im Rezept zeigt je Zeile die kcal und bei Einheiten außer Gramm die gerechnete Grammzahl („2 EL Öl = 30 g · 270 kcal“). Die Aufschlüsselung „Nährwerte je Zutat“ zeigt das gerechnete Produkt mit Hersteller und kcal, dazu die Vergleichswerte der Quelle.
9. **Hersteller:** Markenprodukte zeigen in Listen den Hersteller statt „eigen“/„BLS“; die BLS-Quellenangabe bleibt auf Detailseite und in der Lebensmittel-Liste.

**Suche nach deutscher Wortbildung:** Zuerst zählt das Hauptwort (erstes Wort): gleich vor „endet mit“ vor „beginnt mit“, denn „Speisesalz“ ist ein Salz, „Salzkartoffeln“ sind Kartoffeln. Erst danach zählt, wie oft der Begriff sonst im Namen steht. Vorher lieferte „Salz“ zuerst „Salzkartoffeln (Kartoffeln mit Salz gekocht)“.

**Oft Gegessenes zuerst (2026-10-31):** Beim Eintragen zählt nach dem Hauptwort, an wie vielen Tagen ein Lebensmittel in den letzten `frequency_window_days` (Vorgabe 90) im Tagebuch stand; ein Tag in derselben Mahlzeit zählt doppelt. Gezählt wird bei jeder Suche direkt aus `diary_entry`, es gibt keinen eigenen Zähler (keine Kopie, die nach Löschen oder Ändern veraltet). `foods` kennt das Tagebuch nicht: `diary` liefert die Gewichte, die Seite „Eintragen“ reicht sie an `search_foods` weiter. Weil die Häufigkeit erst nach dem Hauptwort kommt, überholt ein oft gegessenes „Weizenbrot“ bei „ei“ kein „Hühnerei“. Auch in den übrigen Wörtern zählt ein Wortende jetzt vor einem Wortanfang („Hühnerei“ vor „Eigelb“), ein Treffer im Hauptwort geht dabei vor. Rezepte beim Eintragen sind genauso sortiert (nach den Vorschlägen von gestern, sonst alphabetisch). Wählt man ein Lebensmittel, stehen Menge und Einheit vom letzten Mal im Formular; eine selbst getippte Menge bleibt stehen.

**Planen**

1. Im Rezept „Einplanen“ tippen oder im Plan beim Tag auf „+“.
2. Tag und Portionen wählen (Vorgabe: Standardportionen), ohne Mahlzeit. Vom Rezept aus fragt die Seite nur nach Tag und Portionen, aus dem Plan heraus zusätzlich nach dem Rezept. Die Einkaufsliste rechnet die Mengen auf die geplanten Portionen um (geändert am 2026-10-25, vorher galten immer die Standardportionen).
3. Der Plan zeigt drei Tage zurück und zwei Wochen voraus, wahlweise als waagerecht scrollbare Spalten (heute ganz links) oder als Liste (heute direkt unter der festen Kopfzeile); je Tag nur die Rezepttitel.
4. Ein Tipp auf ein Rezept öffnet Aktionen: Rezept öffnen, auf einen anderen Tag verschieben (bei vergangenen Tagen „Auf heute“), entfernen.
5. Cookidoo-Rezepte haben einen Button „In Cookidoo öffnen“, um sie dort einzuplanen.

**Loggen**

1. Eingetragen wird nur auf der Seite „Heute“; mit ← und → lassen sich dort auch andere Tage nachtragen. Ganz oben zeigt ein Halbkreis den Stand gegen das Tageslimit: gefüllt ist das Gegessene, in der Mitte steht der Rest (oder die Überschreitung). Darunter Balken für Eiweiß, Fett und KH gegen die Ziele.
2. Darunter stehen die für den Tag geplanten Rezepte; „Eintragen“ übernimmt eines mit Mahlzeit und gegessenen Portionen (Vorgabe 1, Schritte 0,25) und markiert es als eingetragen.
3. Dann die vier Bereiche Frühstück, Mittag, Abendessen, Snacks, je mit „+“ zum Hinzufügen:
   - **Rezept:** Auswahl aus der Rezeptliste, Portionen wählen. Die Liste ist nach der Mahlzeit vorgefiltert (`meal_categories`, z. B. Snacks → Snack), ein Chip „Alle Rezepte“ hebt den Filter auf. Bei den Mahlzeiten aus `suggest_yesterday_meals` (Mittag, Snacks) steht das Rezept, das am Vortag in **derselben Mahlzeit** eingetragen wurde, oben mit dem Hinweis „gestern“, ist vorausgewählt und bringt seine Portionen mit. Ein Rezept aus dem Plan bleibt immer auswählbar, auch wenn der Filter es sonst ausblenden würde.
   - **Lebensmittel:** einzelnes Lebensmittel, Menge in g oder als Einheit
   - **Text** (Stufe 4): freie Eingabe wie „200 g Skyr, 1 Banane“, zeilenweise geparst und gegen `foods` gematcht
4. Jeder Eintrag wird ein `diary_entry` mit Nährwert-Snapshot; nur diese Einträge zählen für den Tagesbalken.

## Lebensmitteldaten aus BLS 4.0

Der Bundeslebensmittelschlüssel liefert rund 7.140 Lebensmittel mit Werten pro 100 g; er wird einmal am Rechner umgewandelt und dann per Migration eingespielt. In der Datenbank bleiben davon nur die Zutaten (rund 2.760).

| Schritt | Wo | Was |
| --- | --- | --- |
| Umwandeln | Rechner, `tools/bls_convert.py` | Excel-Datei des MRI → `tellerplan/app/data/bls_4_0.csv` mit BLS-Code, Name, Art (`kind`: Zutat, Fertigprodukt, nur gegart, Grundrezept, Gericht; Regeln in `tools/bls_kinds.py`) und sieben Nährwerten (kcal, Eiweiß, Fett, KH, Ballaststoffe, Zucker, Salz); „TR“/„<LOD“ → 0, „-“ → leer |
| Einspielen | Add-on-Start, Migration `0005` | Lebensmittel mit `source = bls` und BLS-Code als `source_id`; vorhandene Einträge werden über den Code aktualisiert, Rezeptverweise bleiben erhalten |
| Reduzieren | Add-on-Start, Migration `0023` | Entfernt alles außer Zutaten (Entscheidung 2026-12-24: Gekocht wird mit Rohzutaten, Fertiges kommt als REWE-Produkt dazu). Einträge, die in Rezept, Tagebuch oder Grundzutat vorkommen oder eigene Angaben tragen, bleiben |
| Anzeigen | Lebensmittel-Seiten | Kennzeichen „BLS“ bzw. „eigen“, Quellenangabe (CC BY 4.0); BLS-Werte schreibgeschützt, Einheiten (z. B. 1 Stück) ergänzbar |

Eine neue BLS-Version heißt: CSV neu erzeugen und eine weitere Datenmigration nach dem Muster von `0005` anlegen, die nur Einträge mit `kind = ingredient` neu anlegt. BLS kennt keine Portionsgrößen; Einheiten pflegt der Nutzer pro Lebensmittel.

**Suche:** Bei knapp 3.000 Einträgen reicht SQL mit einem normalisierten Suchschlüssel (Kleinschreibung, Wörter zusammengeschrieben, also „haferflocken“ = „Hafer Flocken“) plus Ranking in Python: ganzes Wort vor Wortende vor Wortanfang, Treffer im ersten Wort (BLS-Namen beginnen mit dem Lebensmittel), dann „roh“, eigene Einträge und kurze Namen. Ohne Treffer folgt eine unscharfe Suche mit `rapidfuzz` („brokkoli“ → „Broccoli roh“). FTS5 ist damit vorerst nicht nötig; mehrdeutige Kurzwörter wie „ei“ löst später das Alias-Lernen.

## Produkte aus REWE und Open Food Facts

Festgelegt am 2026-10-26. Schritt-für-Schritt-Anleitung in [[Datenpflege]]. Markenprodukte (z. B. die Milch als Standard der Grundzutat „Milch“) kommen am Rechner zusammen und werden als Datei im Format `tellerplan-foods` importiert (Einstellungen → „Importieren“).

1. **Favoriten aus dem Browser:** `tools/rewe_har_extract.py` liest einen Firefox-HAR-Mitschnitt und übernimmt nur feste Felder: Favoriten (Produkt-ID, Name, Packung, Link), Bestellpositionen (Titel, EAN, Menge, Kategorie) und im Browser geöffnete Produktseiten. Preise, Kennungen, Telefonnummer, Kommentare und Adressen werden verworfen; ein Selbsttest bricht ab, falls doch etwas davon in einer Ausgabe landet. Die HAR-Datei selbst enthält Cookies und Bestelldaten und wird nach dem Extrahieren gelöscht.
2. **Nährwerte:** `tools/rewe_fetch.py` fragt selbst nichts bei REWE an – automatisierte Abrufe lehnt REWE ab (403), und diese Sperre wird nicht umgangen. Quellen: im Browser geöffnete Produktseiten (JSON-LD mit Barcode und Hersteller, Nährwerttabelle nach GS1) und Open Food Facts über den Barcode (gedrosselt, bei 429 Pause). Was fehlt, steht in einer Linkliste (`…_offen.html`), die man im Browser bei laufendem Mitschnitt abarbeitet.
3. **Import:** Wiedererkennung am Barcode, sonst an Quelle und Quell-ID; ein erneuter Import aktualisiert Nährwerte, Hersteller und Packung, von Hand gepflegte Einheiten und Kurznamen bleiben. Angaben je 100 ml werden wie je 100 g gespeichert, dazu die Einheiten „ml“ (1 ml = 1 g) und „l“; aus der Packungsgröße entsteht die Einheit „Packung“.
4. **Suche:** Bei Markenprodukten zählt das erste Wort nach Hersteller und „Bio“ als Hauptwort („Berchtesgadener Land Bio Milch“ → „Milch“).

Stand der ersten Runde: 185 Favoriten, 24 Produkte mit Nährwerten (23 über Open Food Facts), der Rest in der Linkliste.

## Importer

Alle Importer erfüllen dasselbe Interface `parse(eingabe) → RecipeDraft` und liefern nie Nährwerte.

**Kochschritte** (seit 0.7.1, [[Version-0.8.0]]): Ein Entwurf darf Kochschritte mitbringen (Feld `instructions`, Liste von Zeilen). Der Import setzt sie nur, wenn das Rezept noch keine hat, auch bei einem erneuten Import; beim Kochen überarbeitete Schritte bleiben immer. Eine Zeile `## Titel` ist eine Abschnittsüberschrift: Die Kochen-Seite zeigt sie ohne Nummer, die Schritte zählen über die Abschnitte weiter. Cookidoo zeigt die Schritte nicht auf der öffentlichen Seite; sie kommen angemeldet über `cookidoo.CookidooAccount.recipe_steps` (`get_recipe_details`), `modules/importers/cookidoo_steps.py` macht daraus Text (Tags weg, Thermomix-Symbole als Wörter: Linkslauf, Sanftrührstufe, Teigstufe, Andicken).

| Quelle | Eingabe | Weg | Stand |
| --- | --- | --- | --- |
| Cookidoo (einzeln) | Teilen-Menü der Cookidoo-App | Kurzbefehl schickt URL + Seitentext per POST an `/api/v1/import/text` | Kurzbefehl existiert, Ziel wird die eigene API statt Health |
| Cookidoo (Sammlung) | Sammlung als JSON aus dem Ranking-Widget (ID, Titel, Portionen, Link …) | `tools/cookidoo_fetch.py` lädt je ID die öffentliche Rezeptseite gedrosselt, nimmt aus den strukturierten Daten (JSON-LD, schema.org/Recipe) nur `recipeIngredient` und schreibt Entwürfe im Format `tellerplan-recipes` | Umgesetzt 2026-10-25: 172 Rezepte, 2.529 Zeilen |
| Chefkoch | Rezept-URL oder ID, auch als Liste (Kochbuch) | Inoffizielle API `api.chefkoch.de/v2/recipes/<ID>` (JSON, ohne Anmeldung): `chefkoch.py` holt, `modules/importers/chefkoch_recipe.py` baut den Entwurf, `web/recipe_import.py` steuert; Einstellungen → Importieren | Seit 0.7.6 ([[Version-0.8.0]], Entscheidungen 13 und 14) |
| Einfach Backen | Rezept-URL, auch als Liste | JSON-LD der Rezeptseite: `einfachbacken.py` holt, `modules/importers/einfachbacken_page.py` baut den Entwurf, `web/recipe_import.py` steuert (gemeinsam mit Chefkoch); Einstellungen → Importieren | Seit 0.7.9 ([[Version-0.8.0]], C2) |
| Link (alle drei Quellen) | Adresse eines Rezepts | Rezepte → „Aus Link“ (`web/pages/recipe_link.py`), für alle Benutzer: erkennt die Quelle am Host, importiert und öffnet das Rezept; Vorhandenes wird nur geöffnet, ein leerer Platzhalter gefüllt | Seit 0.7.10 ([[Version-0.8.0]], C3) |
| Eigene Rezepte (Datei) | JSON im Format `tellerplan-recipes` mit `"source": "manual"` | Hochladen unter Einstellungen → Importieren, siehe [[Datenpflege#Eigene Rezepte als Datei]] | Format festgelegt 2026-12-24 ([[Version-0.8.0]], C4) |
| Freitext | Eingefügte Zutatenliste | Zeilenweise parsen | Immer verfügbar als Fallback |

**Kategorien** (festgelegt am 2026-10-28): Die Kategorie eines Rezepts wird aus `recipe_categories` gewählt (Frühstück, Hauptgericht, Beilage, Snack, Salat, Dessert, Getränk, Grundrezept, seit 0.7.4 Vorspeise). Kategorien aus `hidden_recipe_categories` (Vorgabe Vorspeise) fehlen in der Rezeptliste unter „Alle“ und „★ Favoriten“; ihr Chip und die Suche zeigen sie, die Rezeptauswahl im Plan und beim Eintragen bleibt vollständig. Migration 0013 stellt die Sammelkategorien aus Cookidoo um: „Snack/Beilage“ → Snack, „Grundrezept/Getränk“ → Grundrezept; der Importer übersetzt sie ebenso. Ein erneuter Import überschreibt eine schon gesetzte Kategorie nicht, damit von Hand Nachgeschärftes bleibt. Eine ältere Kategorie, die nicht mehr in der Liste steht, bleibt beim Bearbeiten wählbar.

Der Cookidoo-Abruf läuft am Rechner, nicht auf dem Pi. Das hält Login-Fragen und Abruflast vom Pi fern; der Pi nimmt nur fertige Entwürfe an, hochgeladen unter Einstellungen → „Rezepte importieren“. Bestehende Rezepte werden über Quelle und Quell-ID erkannt (eindeutiger Index) und nicht doppelt angelegt; ein erneuter Import aktualisiert Titel, Portionen, Kategorie, Link, Notiz und Vergleichswerte, lässt aber Zutaten und Zuordnungen unverändert.

**Zeilenparser** (`modules/importers/line_parser.py`): Menge mit Brüchen und Bereichen (Mittelwert), Zusätze wie „geh.“ als Notiz, Einheiten in einheitlicher Schreibweise („Prisen“ → „Prise“, „Pck.“ → „Packung“), Notizen aus Klammern und nach „, “. Eine Menge ohne Einheit bekommt „Stück“, nie Gramm (K9).

**Migrationen und SQLite:** Während der Migrationen sind Fremdschlüssel ausgeschaltet. SQLite baut Tabellen für manche Änderungen neu auf; mit aktiven Fremdschlüsseln hätte ON DELETE CASCADE dabei abhängige Zeilen gelöscht (beim Bau von 0010 durch einen Test aufgefallen).

## UI und Übernahme des Ranking-Widgets

Das Widget „Protein-Ranking Fürth“ wird die Rezeptauswahl der App, und sein Look wird das Designsystem für alle Seiten.

**Was übernommen wird**

- Score-Regler Eiweiß/Kalorien, Kategorie-Chips, Quellen-Chips (seit 0.7.10, Schritt C4), Suche, Stern für Favoriten, Leiste unten mit Durchschnittswerten
- Score = `w·P̂ + (1−w)·(1−K̂)`, P̂ und K̂ auf Min/Max der gezeigten Kategorie normiert; Standard w = 0,7
- Farb-Tokens: Grün für Eiweiß, Orange für kcal, Hell- und Dunkelmodus, Schriften Bricolage Grotesque, IBM Plex Sans und Mono
- Schmale Spalte, Sticky-Filter oben, mobil zuerst

**Was sich ändert**

- Daten kommen aus `/api/v1/recipes` statt aus eingebettetem JSON
- kcal und Eiweiß pro Portion sind berechnet; Rezepte mit offenen Zutaten tragen ein Kennzeichen (z. B. „9/11“)
- Neue Aktionen je Zeile: „Einplanen“, „Bearbeiten“, „In Cookidoo öffnen“
- Favoriten liegen in der Datenbank statt im Browser

**Seiten**

Die Tab-Leiste hat vier Einträge: **Heute · Plan · Rezepte · Keller** (Keller seit 0.6.2, entschieden 2026-11-29, siehe [[Version-0.7.0]]). Einstellungen erreicht man über das Zahnrad oben rechts auf „Heute“, die Lebensmittel über die Einstellungen sowie beim Eintragen und beim Zuordnen von Zutaten. Festgelegt am 2026-10-25: Heute und Plan braucht man täglich, Rezepte beim Planen, Lebensmittel und Einstellungen nur gelegentlich.

| Seite | Inhalt |
| --- | --- |
| Heute | Tages-Dashboard: Halbkreis kcal gegen Limit, Makro-Balken, geplante Rezepte zum Übernehmen, vier Mahlzeiten mit Einträgen; einziger Ort zum Eintragen |
| Rezepte | Ranking-Ansicht mit Filtern |
| Rezept | Zutatenliste mit Matching-Status, Grammzahl und kcal je Zutat, Nährwerte pro Portion; Kategorie per Auswahl; Buttons Einplanen, Kochen, Bearbeiten und rechts „In Cookidoo öffnen“ |
| Kochen | Unterseite eines Rezepts: nummerierte Kochschritte, links schmal die mitlaufende Zutatenliste; die Schritte erscheinen nur hier |
| Plan | 3 Tage zurück bis 2 Wochen voraus, Spalten oder Liste (Umschalter oben rechts), nur Rezepttitel, Portionen ändern, Verschieben auf andere Tage; Knopf „🛒 Einkaufsliste“ |
| Einkaufsliste | Unterseite des Plans: Prüfung der Rezepte und Portionen vor dem Senden an Bring, Artikel mit Mengen und Rezepten, übersprungener Vorrat, Liste als Text zum Kopieren |
| Einstellungen | Zahnrad auf „Heute“: Tageslimit kcal und Makro-Ziele, Bring-Liste und Vorrat, Link zu den Lebensmitteln; Mahlzeitnamen und API-Token nur in Home Assistant |
| Lebensmittel | Unterseite der Einstellungen: Suche in BLS/OFF/eigenen, eigenes Lebensmittel mit Hersteller anlegen, Einheiten und Kurzname pflegen |
| Zuordnen | Von Rezepte aus: offene Zutatennamen → Grundzutat, Grundzutaten ohne Produkt, fehlende Einheiten |
| Grundzutaten | Standardprodukt, weitere Produkte, Namen, „ohne Nährwerte“ |
| Zeile im Rezept | Name, Menge, Einheit, Grundzutat und Produkt nur für dieses Rezept |

## Tech-Stack, Repo-Struktur, Konfiguration, Deployment

Python mit FastAPI und SQLite, serverseitig gerendert, ohne Frontend-Build; Veröffentlichung über GitHub als Home-Assistant-Add-on-Repository.

| Ebene | Wahl |
| --- | --- |
| Backend | Python 3.14, FastAPI, SQLAlchemy 2, Alembic für Migrationen |
| Datenbank | SQLite in `/data/app.db`; Lebensmittelsuche über normalisierten Suchschlüssel, FTS5 erst bei Bedarf |
| Frontend | Jinja-Templates, HTMX für Formulare, Vanilla JS für Ranking und Plan |
| Matching | `rapidfuzz` für Ranking und unscharfe Suche, eigener Zeilenparser für Menge/Einheit |
| Fotos | `Pillow`: Fotos im Keller drehen (EXIF), verkleinern, als JPEG ohne Metadaten speichern (seit 0.6.4) |
| Tests und Qualität | pytest, Ruff |
| Betrieb | HA-Add-on mit Ingress; Port 8099 mit API-Token für Kurzbefehle |

```
tellerplan-ha/
├── CLAUDE.md
├── repository.yaml
├── .github/workflows/   ci.yml · release.yml
├── docs/                Projektdoku (Obsidian), Einstieg Start.md
├── tools/               Skripte für den Rechner, z. B. cookidoo_fetch.py · bls_convert.py
└── tellerplan/          ← Add-on
    ├── config.yaml · Dockerfile · run.sh
    └── app/
        ├── main.py · settings.py
        ├── modules/  foods · nutrition · recipes · importers · planner · shopping · diary · users · inventory
        ├── cookidoo.py · chefkoch.py · einfachbacken.py   Abruf der Rezeptquellen
        ├── api/v1/
        ├── web/      templates/ · static/tokens.css
        ├── migrations/
        ├── scripts/  seed_demo.py · import_inventory.py · fetch_cookidoo_steps.py
        └── tests/
```

**Konfiguration:** Eine Datei `settings.py` liest `options.json` (lokal `./dev/options.json`, im Add-on `/data/options.json`). Darin stehen die Vorgabeziele (kcal-Limit, Makros), Mahlzeitnamen, Rezeptkategorien mit Vorfilter je Mahlzeit, Vorschlag vom Vortag, Standard-Einheiten, API-Token und Datenbankpfad; im Code gibt es keine weiteren Konstanten. Einzige Ausnahme (seit 0.5.13): eigene Tagesziele je Benutzer stehen in der Tabelle `goal`; ohne eigene gelten die Vorgabeziele aus den Optionen. Beschreibung aller Optionen in `tellerplan/DOCS.md`.

**Deployment:** Push lässt CI laufen. Ein Tag `vX.Y.Z` baut das arm64-Image nach GHCR, Home Assistant zeigt das Update an. Datenbank-Migrationen laufen beim Start des Add-ons automatisch; steht eine an, sichert `serve.py` die Datenbank vorher als `app.db.<Zeitstempel>.bak` (die letzten drei bleiben).

**Lokal:** `uvicorn main:create_app --factory --reload` auf `localhost:8000`, Test am iPhone über die PC-IP im WLAN.

**Rechte des Add-ons:** Jedes Add-on läuft in einem abgeschotteten Container und darf von sich aus nicht mit Home Assistant sprechen. Zwei Schalter in `tellerplan/config.yaml` öffnen gezielt je einen Zugang. Gemeint ist die `config.yaml` des Add-ons, nicht die `configuration.yaml` von Home Assistant.

| Option | Öffnet den Zugang zu … | Wofür Tellerplan das braucht |
| --- | --- | --- |
| ~~`hassio_api: true`~~ (entfernt in 0.5.7) | Supervisor-API (`http://supervisor/…`): Verwaltung von Apps, Backups und System | Nicht nötig: Die eigenen Optionen (`GET /addons/self/info`, `POST /addons/self/options`) darf jedes Add-on auch ohne diesen Schalter lesen und speichern |
| `homeassistant_api: true` | Home-Assistant-API (`http://supervisor/core/api/…`): Entitäten und Aktionen | Die Einkaufsliste ruft `todo.add_item` für die Bring-Liste auf |

Der Supervisor gibt jedem Add-on beim Start einen Schlüssel als Umgebungsvariable `SUPERVISOR_TOKEN` mit. Tellerplan schickt ihn bei jeder Anfrage mit, und der Supervisor prüft, ob der Zugang laut `config.yaml` erlaubt ist. Ein Passwort oder ein selbst angelegter Token ist nicht nötig.

Wie viel das Add-on in der Supervisor-API darf, legt `hassio_role` fest. Ohne Angabe gilt `default`: Informationen lesen und die **eigenen** Optionen ändern, aber keine anderen Apps steuern und keine Backups anlegen. Das reicht für Tellerplan. `homeassistant_api` erlaubt dagegen grundsätzlich jede Aktion in Home Assistant; Tellerplan nutzt nur `todo.add_item`. Jeder Schalter senkt die Sicherheitsbewertung, die Home Assistant beim Add-on anzeigt; seit 0.5.7 ist nur noch `homeassistant_api` gesetzt.

## Vollbild-App

Festgelegt am 2026-10-25. Über Ingress läuft Tellerplan immer im Rahmen von Home Assistant (Kopfleiste, Menü). Für den Vollbildbetrieb auf dem iPhone ist Tellerplan zusätzlich direkt auf Port 8099 erreichbar und lässt sich in Safari mit „Zum Home-Bildschirm“ als eigenständige Web-App ablegen (`manifest.webmanifest`, Symbol `icon-180.png`).

**Anmeldung über Home Assistant statt eigener Passwörter.** Home Assistant bleibt das Tor: Tellerplan nutzt die OAuth-Anmeldung von Home Assistant (wie die Companion-App) mit PKCE und `state`.

1. Ohne Sitzung leitet jede Seite auf Port 8099 zu `/auth/login`, von dort zur Anmeldeseite von Home Assistant (`homeassistant_url`, leer = gleicher Host, Port 8123). `client_id` ist die Adresse, unter der das iPhone Tellerplan aufruft, z. B. `http://homeassistant.local:8099/`.
2. Home Assistant leitet mit einem Code zu `/auth/callback` zurück. Tellerplan prüft `state`, löst den Code serverseitig ein (im Add-on über `http://homeassistant:8123`) und erhält einen Refresh-Token.
3. Tellerplan fragt mit dem Zugang `auth/current_user` ab (Benutzer-ID, Name, Admin) und legt eine Sitzung an (`web_session`, Migration 0009, Benutzer seit 0018): im Cookie ein Zufallswert, in der Datenbank nur sein Hash, dazu Refresh-Token, `client_id` und der Benutzer.
4. Alle 30 Minuten prüft Tellerplan mit dem Refresh-Token, ob der Zugang noch gilt, und erneuert die Rolle. Hat Home Assistant ihn entzogen, endet die Sitzung; ist Home Assistant nicht erreichbar, gilt sie weiter.
5. „Abmelden“ in den Einstellungen entzieht den Zugang auch in Home Assistant (`/auth/revoke`).

Statische Dateien (CSS, JS, Manifest, Symbole) sind ohne Anmeldung abrufbar; die API unter `/api/…` verlangt weiter den Token. HTMX-Anfragen ohne Sitzung bekommen `HX-Redirect` zur Anmeldung.

## Benutzer, Rollen und Zugriff je Port

Seit 0.5.11 bis 0.5.13 (Plan und Entscheidungen in [[Version-0.6.0]]). Home Assistant ist die einzige Anmeldung, Tellerplan hat keine eigenen Passwörter und keine eigene Rollenpflege.

| | Ingress (Port 8000) | Vollbild-App (Port 8099, Seiten) | API (Port 8099, `/api/…`) |
| --- | --- | --- | --- |
| Wer kommt herein | Nur der Ingress-Proxy `172.30.32.2`; das Panel sehen nur Admins (`panel_admin` auf der Vorgabe) | Jeder freigegebene HA-Benutzer nach der Anmeldung über OAuth | Wer den `api_token` hat (`Authorization: Bearer …`) |
| Wer ist es | Kopfzeilen `X-Remote-User-*` von Home Assistant | Aus der Sitzung (`auth/current_user` bei der Anmeldung) | Kein Benutzer; die API liest nur (Token je Benutzer mit 0.11.0) |
| Schutz gegen Fälschung | Nur der Proxy erreicht den Port | `X-Remote-User-*` werden entfernt, bevor die App sie sieht | – |

- **Freigabe:** `web/access.require_user` prüft jede Seite. Im Add-on muss das Konto in der Benutzerliste von Home Assistant stehen (`config/auth/list` über den Supervisor-Proxy, 60 s zwischengespeichert, bei Ausfall bis 1 h der letzte Stand), aktiv und kein Systemkonto sein. Ist `allowed_users` gesetzt, muss sein Benutzername darin stehen. Sonst erscheint „Kein Zugriff“. Lokal ohne Supervisor gilt ein lokaler Verwalter.
- **Rollen:** Verwalter = Admin in Home Assistant (Gruppe `system-admin`), Benutzer = alle anderen. `require_admin` schützt die Verwalter-Seiten auf dem Server, die Oberfläche blendet sie zusätzlich aus. Wer was darf, steht in [[Version-0.6.0#Wer darf was (entschieden 2026-11-13)]].
- **Je Benutzer:** Tagebuch (`diary_entry.user_id`, streng getrennt, auch für Verwalter) und Tagesziele (`goal`). Lebensmittel, Rezepte, Plan und Einkaufsliste sind gemeinsam.
- **Schreibende Formulare** prüfen die Herkunft (`security.SameOriginMiddleware`, C-H; über Ingress erst seit 0.7.15 wirksam, Befund B15). Zuerst zählt `Sec-Fetch-Site` (der Browser schickt sie nur an HTTPS-Adressen, B23), sonst `Origin` bzw. `Referer`. Über Ingress schickt der Browser bei Formularen `Origin: null` (Home Assistant setzt `Referrer-Policy: no-referrer`); das ist nur erlaubt, wenn die Anfrage vom Ingress-Proxy kommt (B25). Dort schützt das Ingress-Cookie von Home Assistant mit `SameSite=Strict`.
- **JSON-API:** nur auf Port 8099 mit Token. Über Ingress ist sie im Add-on gesperrt (Befund B16).

**Unterwegs:** Ohne Nabu Casa nur über ein VPN zum Heimnetz (Tailscale-Add-on oder Router-VPN); vorerst ausgeklammert. HTTP im Heimnetz entspricht dem bisherigen Zugang zu Home Assistant; HTTPS wird spätestens für die Barcode-Kamera (Stufe 5) nötig.

## Ausbaustufen und offene Punkte

Fünf Stufen, jede einzeln nutzbar. Die Reihenfolge wurde am 2026-10-24 umgestellt: erst die Funktionen mit eigenen Daten (Lebensmittel, Rezepte, Plan, Tagebuch), danach die Importe.

1. **Kern:** Repo, Add-on-Gerüst, CI/Release, UI-Rahmen mit Tab-Leiste, Lebensmittel manuell und als Demo-Set, Nährwertrechnung
2. **Rezepte und Plan:** Rezept-Datenmodell, Rezeptliste im Ranking-Look, Rezept anlegen mit Zutaten aus den Lebensmitteln, Nährwerte pro Portion, 1–2-Wochenplan als Tagesliste
3. **Tagebuch:** vier Mahlzeiten, Tageslimit als Halbkreis und Makro-Balken, Übernahme aus dem Plan mit gegessenen Portionen
4. **Importe:** BLS-Import, Zeilenparser, Matching mit Alias-Lernen und Cookidoo-Sammlung am Rechner (erledigt 2026-10-25); offen: Freitext-Import, Kurzbefehl an die API
5. **Erweiterungen:** Chefkoch, Einfach Backen, Open-Food-Facts-Barcode, Gewicht per Kurzbefehl aus Apple Health (eingeplant als 0.8.0, 0.13.0 und 0.11.0, siehe [[Versionsplan]])

**Vor Stufe 4** (festgelegt am 2026-10-25)

- **Einkaufsliste** (erledigt, im Add-on noch zu testen): Der Knopf „🛒 Einkaufsliste“ im Plan öffnet die Seite „Einkaufsliste“ mit den Planeinträgen von heute bis heute + 14 Tage. Dort bestätigt man Rezepte und Portionen, erst dann gehen die Zutaten der angehakten Rezepte an Bring (Schritt E1 in [[Version-0.8.0]]). Modul `shopping`, nutzt `planner` und `recipes`, rechnet keine Nährwerte.
  - **Zusammenfassen:** Gleiche Artikel (gleicher Einkaufsname) werden je Einheit addiert, nicht in Gramm, weil „5 Stück“ beim Einkaufen mehr hilft als „290 g“: „2 Stück + 3 Stück“ → „5 Stück“, gemischt „1 Dose + 200 g“. Offene Zutaten erscheinen mit ihrem Originaltext; Artikel, die in allen Rezepten optional sind, tragen „optional“.
  - **Vorrat:** Stichwörter in `pantry_keywords` (Regel 6, einstellbar in HA und auf der Einstellseite). Ein Stichwort trifft das erste Wort des Lebensmittelnamens, wenn es damit endet (also nicht „Thunfisch in Öl“); deutsche Zusammensetzungen tragen das Grundwort hinten, also trifft „salz“ „Meersalz“, „zucker“ aber nicht „Zuckerschote“. Übersprungene Artikel zeigt die Seite einklappbar an. Ausgewählte Stichwörter (`pantry_buy_keywords`) kommen ab mehr als `pantry_max_grams` doch auf die Liste, gezählt über alle Rezepte der Auswahl (Schritt E2 in [[Version-0.8.0]]).
  - **Name:** `food.shopping_name`, sonst aus dem BLS-Namen abgeleitet: Teil vor „, “ und „/“, ohne Gehaltsangaben („mind. 30 % Fett“) und ohne „roh“/„reif“ am Ende. „Karotte/Möhre, roh“ → „Karotte“.
  - **Senden:** Je Artikel `todo.add_item` über die Supervisor-API mit dem Namen als `item` und der Menge als `description` (in Bring die Spezifikation). Gesendet werden nur Planeinträge, die noch nicht gesendet wurden (`plan_entry.shopping_sent_at`); „Alles erneut senden“ stellt alle zur Auswahl. Ziel-Liste ist `bring_list_entity` (z. B. `todo.furth`), Recht `homeassistant_api: true`. Tellerplan kennt kein Bring-Passwort. Lokal ohne Supervisor sendet der Knopf nichts; die Seite bietet die Liste zum Kopieren an.
- **Einstellseite** (erledigt, im Add-on noch zu testen): Tageslimit kcal, Eiweißziel sowie Fett- und KH-Ziel lassen sich in der App ändern, bisher geht das nur in Home Assistant unter Add-on → Konfiguration. Beim Speichern schreibt das Add-on seine eigenen Optionen über die Supervisor-API (`POST /addons/self/options`, dafür `hassio_api: true` in `config.yaml`) und lädt danach `settings` neu, ein Neustart ist nicht nötig. Lokal schreibt die Seite direkt in `dev/options.json`. `options.json` bleibt damit die einzige Quelle (Regel 6). Vergangene Tage zeigen danach das neue Ziel, denn Ziele werden nicht pro Tag gespeichert. Seit 0.5.13 sind das nur noch die Vorgabeziele; eigene Ziele je Benutzer gelten ab dem Tag der Änderung (Tabelle `goal`).
- **CI und Release prüfen:** CI läuft bei jedem Push erfolgreich. Der Release-Workflow lief noch nie, es gibt noch keinen Tag; der erste Tag `v0.1.0` muss also das arm64-Image bauen und nach GHCR legen.
- **Live-Betrieb auf dem Raspberry Pi:** Repository in Home Assistant hinzufügen, Add-on installieren, `api_token` setzen und Ingress auf dem iPhone testen. Port 8099 erst freigeben, wenn HTTPS geklärt ist (siehe unten).

**Offene Punkte**

- [x] Wie kommt die Einkaufsliste zu Bring? Über die Bring-Integration von Home Assistant mit `todo.add_item`, am 2026-10-25 von Hand getestet: Artikel und Spezifikation kommen in Bring an. Das Teilen-Menü ist damit nicht nötig.
- [x] Kontrollseite vor dem Senden an Bring? Eine Seite mit allen Zutaten zum Abhaken: Vorratsartikel sind nicht angehakt, alle anderen schon; Mengen lassen sich anpassen, erst „Bestätigen“ schickt die Liste an Bring. Vorerst nicht umsetzen, sondern im Alltag prüfen, ob die direkte Übergabe reicht. **Entschieden am 2026-12-26:** Mit 0.8.0 kommt eine Prüfung der Rezepte und Portionen vor dem Senden (Schritt E1 in [[Version-0.8.0]]). Das Abhaken einzelner Zutaten bleibt eine Idee ohne Version.
- [x] Braucht die Einstellseite `hassio_api` wirklich? Nein, entfernt in 0.5.7: `/addons/self/…` ist für jedes Add-on erreichbar. Auf dem Pi zu bestätigen (Einstellseite speichern); sonst wieder setzen. Siehe [[Version-0.6.0]], A4.
- [x] Vorratsliste: Stichwörter als Option `pantry_keywords` in `options.json` (z. B. „salz“ trifft alle Salz-Einträge aus BLS), einstellbar in HA und auf der Einstellseite. Kein Kennzeichen am Lebensmittel. **Ergänzung entschieden am 2026-12-26:** Braucht der Wochenplan mehr als 500 g eines Vorratsartikels, der in den Einstellungen dafür ausgewählt ist, kommt er trotzdem auf die Einkaufsliste (umgesetzt für 0.8.0, Schritt E2 in [[Version-0.8.0]]).
- [x] Artikelnamen: neues optionales Feld „Einkaufsname“ an `food` (z. B. „Hähnchenbrust“), gepflegt in der Lebensmittel-Ansicht, Migration 0006. Ohne Eintrag wird der Name aus dem BLS-Namen abgeleitet.
- [x] REWE-Produktnummer: optionales Feld `food.rewe_id` (Migration 0016), gepflegt in der Lebensmittel-Ansicht (Nummer oder Link der Produktseite, auch bei BLS); der Lebensmittel-Import übernimmt sie aus `rewe_id` oder dem Link `url`. Grundlage für die Idee, aus der Bring-Liste einen REWE-Warenkorb mit den Standardprodukten zu füllen (Abholung).

**Befunde der Projektprüfung vom 2026-10-25**

Alle offenen Befunde sind seit 2026-11-13 einer Version zugeordnet (meist 0.6.0); neue Befunde folgen der Regel in [[Versionsplan#Regel für Befunde]].

Konzept, nach Gewicht:

- [x] **K1 Einkaufsliste erneut senden:** Der Knopf sendete jedes Mal alle Zutaten der nächsten 14 Tage; Bring setzte schon Gekauftes wieder auf „zu kaufen“. *Behoben:* Jeder Planeintrag merkt sich `shopping_sent_at` (Migration 0008); gesendet werden nur neue Rezepte, und erst wenn alle Artikel ankommen. „Alles erneut senden“ auf der Seite Einkaufsliste schickt alle. Bleibt: Steht ein Artikel noch ungekauft in Bring, ersetzt ein neues Rezept mit demselben Artikel dessen Mengenangabe, statt sie zu addieren.
- [x] **K2 Vorrat trifft eingelegte Lebensmittel:** Geprüft wurde jedes Wort des BLS-Namens, daher fiel „Thunfisch in Öl“ als Vorrat weg. *Behoben:* Nur das erste Wort des Namens zählt (bei BLS das Lebensmittel selbst); offene Zeilen wie „1 TL Salz“ weiter Wort für Wort.
- [x] **K3 Sicherung beim Start:** Kopierte nur `app.db` ohne WAL-Datei und überschrieb bei jedem Start die einzige Kopie. *Behoben:* Gesichert wird nur, wenn eine Migration ansteht, mit der Backup-Funktion von SQLite (enthält die WAL-Daten), als `app.db.<Zeitstempel>.bak`; die letzten drei bleiben.
- [x] **K4 HA-Sicherung „hot“** (behoben 0.5.1: `backup: cold`)**:** Home Assistant kopiert `/data` bei laufender SQLite-Datenbank; die Kopie kann inkonsistent sein. Abhilfe: `backup_pre` mit Checkpoint oder `backup: cold`.
- [x] **K5 Zeitzone:** `date.today()` nutzte die Zeit des Containers. *Behoben:* Zentrale Uhr `clock.py` mit der Zeitzone aus `TZ` (setzt der Supervisor) und den Zeitzonendaten aus dem Paket `tzdata`; der Start schreibt Zeitzone und Datum ins Protokoll.
- [x] **K6 Planportionen und „eingetragen“** (2026-11-13: kein Befund, Komfort-Idee, zum Abschluss von 0.6.0 bewerten, siehe [[Version-0.6.0]])**:** Ein Planeintrag gilt nach der ersten eingetragenen Portion als erledigt; Reste (Meal-Prep) bildet das Modell nicht ab. Nach dem Verschieben erscheint ein eingetragener Eintrag wieder als offen.
- [x] **K7 Doku und Umsetzung** (behoben 0.5.8: Datenmodell und Systemübersicht nachgezogen; `goal`, `weight` als geplant, `import_job` als Idee markiert).
- [x] **K8 Zwei Schreiber für die Optionen** (behoben 0.5.1: Grundlage sind die Optionen beim Supervisor, gespeichert wird nur Geändertes)**:** Eine Änderung in HA ohne Neustart geht verloren, wenn danach die Einstellseite speichert (letzter Schreiber gewinnt).
- [x] **K9 Zutat ohne Einheit = Gramm** (geprüft 0.5.3: Parser setzt immer eine Einheit, fehlende Schreibweisen ergänzt)**:** „2 Eier“ ohne Einheit zählt als 2 g. Der Zeilenparser in Stufe 4 muss immer eine Einheit setzen.
- [x] **K10 Einheiten-Schreibweisen** (behoben 0.5.3: `modules/foods/units.py`, Umrechnung kg/l)**:** Die Einkaufsliste addiert je Einheitstext; „EL“/„el“, „g“/„kg“, „Stück“/„Stk.“ bleiben getrennt.
- [x] **K11 Zeiträume** (behoben 0.5.3: ein Zeitraum `plan_horizon`, überall bis heute + 14)**:** Der Plan zeigt bis heute + 14, die Einkaufsliste rechnet bis heute + 13.
- [x] **K12 Ingress-Port im internen Netz offen:** Andere Add-ons erreichten Port 8000 ohne Login. *Behoben mit der Vollbild-App:* Im Add-on nimmt Port 8000 nur Anfragen vom Ingress-Proxy `172.30.32.2` an; lokal ohne Supervisor bleibt er offen.
- [x] **K13 Browser-Cache nach Updates** (behoben 0.5.3: Inhalts-Hash `?v=` an statischen Dateien)**:** CSS und JS ohne Version im Link; das iPhone kann alte Dateien behalten.
- [ ] **K14 Port 8099 nur HTTP:** siehe offener Punkt HTTPS unten.
- [x] **K15 Snapshot mit vier Nährwerten** (behoben 0.5.8: Migration 0017, `Nutrients` mit Ballaststoffen, Zucker, Salz; unbekannt statt 0).
- [x] **K18 Keine Statusmeldung nach „Einkaufsliste“** (gefunden 2026-11-13, behoben 0.5.4: Senden im Hintergrund mit Fortschritt).
- [x] **K19 Bring wird zugemüllt** (gefunden 2026-11-13, behoben 0.5.4/0.5.5): Erneutes Klicken sendete alles doppelt; vorhandene Artikel werden jetzt ergänzt statt neu angelegt, je Rezept abgehakt. [[Version-0.6.0]], A3b.
- [x] **K24 Rezept fälschlich unvollständig** (gefunden 2026-11-13, behoben 0.5.15: Gewürz mit Standardprodukt zählte doppelt, „10/9 Zutaten“).
- [x] **K25 Offene Zutat hervorheben** (Wunsch 2026-11-13, umgesetzt 0.5.15: Zeile farbig hinterlegt).
- [x] **K26 Geplantes Rezept beim Eintragen austauschbar** (gefunden 2026-11-13, behoben 0.5.16: nur Mahlzeit und Portionen wählbar).
- [x] **K27 App-Symbol in Firefox auf dem iPhone** (gefunden 2026-11-29, behoben 0.5.17: Symbole auch unter `/apple-touch-icon.png` und `/favicon.ico`; am iPhone bestätigt).
- [ ] **K28 Entzug der Admin-Rolle nicht live getestet** (gefunden 2026-11-29): offenes Risiko, nach 0.7.0 und dann nach 0.9.0 verschoben (Entscheidung 2026-12-19), muss vor 0.10.0 erledigt sein ([[Versionsplan#0.9.0 – 3D-Ansicht des Kellerabteils]]).
- [x] **K23 Plan springt nach dem Bearbeiten zum Tag** (gefunden 2026-11-13, behoben 0.5.8: Plan bleibt an der Stelle).
- [x] **K22 Gesperrte Knöpfe sehen aktiv aus** (gefunden 2026-11-13, behoben 0.5.6).
- [x] **K21 Ergänzen in Bring traf den falschen gleichnamigen Eintrag** (gefunden 2026-11-13, behoben 0.5.6: `uid` wird vor dem Update nachgeschlagen).
- [x] **K20 Produktname statt Grundzutat auf der Einkaufsliste** (gefunden 2026-11-13, behoben 0.5.4: Grundzutat als Name, Produkt in den Details). Das Produkt in den Details entfällt wieder (Entscheidung 2026-12-26, Schritt E3 in [[Version-0.8.0]]).
- [x] **K17 Einstellungen kommen nicht in Home Assistant an** – geschlossen 2026-11-13, kein Befund (falsch beobachtet beim Pi-Test von 0.5.1; die Einstellseite schreibt in den Reiter „Konfiguration“).
- [x] **K16 Jeder HA-Benutzer darf alles** (gefunden 2026-11-13, behoben 0.5.11): Die Vollbild-App prüft nur, ob jemand bei Home Assistant angemeldet ist, nicht wer und mit welcher Rolle. Jeder HA-Benutzer, auch ohne Admin-Rechte, kann so die Add-on-Optionen schreiben und den Cookidoo-Zugang verbinden oder trennen. Eingeplant in 0.6.0 ([[Version-0.6.0]], B2). Sofortmaßnahme in 0.5.10 (nur Admins), seit 0.5.11 Rollen: Verwalter-Seiten nur für Admins, alle anderen mit den Rechten eines Benutzers.

Code, nach Gewicht:

- [x] **C-A Senden blockiert** (behoben 0.5.4: Senden im Hintergrund, 5 s je Artikel)**:** `send_to_todo_list` rief Home Assistant nacheinander mit 10 s Timeout je Artikel auf; bei hängendem Supervisor brach der Ingress-Proxy vorher ab.
- [x] **C-B Kaum Logging:** *Behoben:* Protokolliert werden Start (Zeitzone, Sicherung), jede Ablehnung durch den Supervisor, jedes Senden der Einkaufsliste mit Ergebnis und gespeicherte Optionen.
- [x] **C-C Zwei Quellen für Optionen** (behoben 0.5.1: Test vergleicht `settings.py`, `config.yaml` und `options.example.json`)**:** `settings.py` und `config.yaml` pflegen Optionen und Wertebereiche getrennt; kein Test prüft, ob sie übereinstimmen.
- [x] **C-D Optionen nicht atomar geschrieben** (behoben 0.5.1: atomar über `files.write_text_atomic`, Fehler nach dem Supervisor-Aufruf mit Meldung)**:** Abbruch beim Schreiben beschädigt `options.json`; schlägt das Schreiben nach dem Supervisor-Aufruf fehl, weichen HA und App voneinander ab.
- [x] **C-E Netzwerk im Fachmodul** (behoben 0.5.4: Senden wird hereingereicht)**:** `modules/shopping` importiert `supervisor` direkt; das Senden sollte hereingereicht werden.
- [x] **C-F Keine zentrale Uhr:** *Behoben mit K5:* alle Seiten nutzen `clock.today()`.
- [x] **C-G Testlücken** (behoben 0.5.4/0.5.5: Datumsgrenzen, Coverage-Bericht, aufgezeichnete Antwort von `todo.get_items`).
- [x] **C-H Kein CSRF-Schutz** (behoben 0.5.7: `security.SameOriginMiddleware` prüft `Origin`/`Referer` bei schreibenden Anfragen der Oberfläche).
- [x] **C-J INFO-Meldungen fehlen im Protokoll** (gefunden 2026-11-13, behoben 0.5.2): Die Migration beim Start setzte über `alembic.ini` den Root-Logger auf WARNING.
- [x] **C-M Lücke in `opentelemetry-api` 1.45.1** (gefunden 2026-11-13 durch `pip-audit` in der CI, behoben 0.5.14: Pin auf 1.45.2).
- [x] **C-L Tests erreichten das echte Home Assistant** (gefunden 2026-11-13, behoben 0.5.11: Netzsperre in allen Tests, Testadressen mit `.test`).
- [x] **C-K Zeitstempel der Sicherung in Container-Zeit** (gefunden 2026-11-13, behoben 0.5.4): `db.backup_database` nutzte `datetime.now()` statt `clock.now()`.
- [x] **C-I Kleinigkeiten** (behoben 0.5.3, siehe [[Version-0.6.0]])**:** `add_entry` fällt bei 0 Portionen still auf den Standard zurück; `ShoppingItem.optional` hängt indirekt an `recipes`; Modul `options.py` vs. Route `/settings`. Erledigt: `supervisor` und `clock` in `known-first-party`.

Vor dem Tag `v0.1.0` behoben (2026-10-25): K1, K2, K3, K5, C-B, dazu C-F.

**Weitere offene Punkte**

- [ ] Einkaufshistorie aus REWE-Bestellungen nutzen (z. B. „was kaufe ich tatsächlich“, Mengen für die Einkaufsliste)? Vorerst nur als Todo; die Bestellseite enthält Telefonnummer, Bestellnummer und Abholdaten, `tools/rewe_har_extract.py` übernimmt davon nur Titel, EAN, Menge und Kategorie.
- [ ] Open Food Facts: einzelne Markenprodukte per Suche nach Name oder Barcode übernehmen (`source = off`, Barcode als Quell-ID), nicht die ganze Datenbank (mehrere Millionen Produkte, schwankende Qualität, ODbL). Vorschlag vom 2026-10-25, noch nicht umgesetzt.
- [ ] Konfigset für Grundzutaten exportieren/importieren (Namen, Standardprodukte über Quelle + Quell-ID), um sie am Rechner vorzubereiten.
- [x] Liefern Chefkoch und Einfach Backen strukturierte Rezeptdaten? Ja, geprüft in K1 ([[Version-0.8.0]]); Chefkoch zusätzlich über seine API.
- [x] Welche Nährstoffe werden übernommen? Aus BLS die sieben vorhandenen Felder (kcal, Eiweiß, Fett, KH, Ballaststoffe, Zucker, Salz); weitere lassen sich aus der Excel-Datei nachziehen. Offen bleibt, welche davon die Oberfläche zeigt.
- [ ] HTTPS für die API auf Port 8099, vor dem Cookidoo-Kurzbefehl in Stufe 4: Bisher spricht der Port direkt HTTP, ein Token von unterwegs ginge unverschlüsselt. Optionen: Zertifikate von Home Assistant einbinden (`map: ssl` in `config.yaml`, uvicorn mit `/ssl/fullchain.pem` und `/ssl/privkey.pem`) oder Zugriff über einen vorhandenen Reverse Proxy. Ingress ist nicht betroffen, dort übernimmt Home Assistant HTTPS. Lokal bleibt HTTP; Browser-Funktionen wie Kamera (Barcode, Stufe 5) oder Bildschirm wach halten brauchen auf dem iPhone eine HTTPS-Verbindung, also Ingress.
- [x] Kochschritte von Cookidoo übernehmen? Entschieden am 2026-10-25: im ersten Schritt nicht, zum Kochen genügt „In Cookidoo öffnen“. Später ergänzen; dafür Regel 2 erweitern. **Umgesetzt in 0.7.1** (Regel 2 erweitert, neue Platzhalter bringen ihre Schritte mit; den Bestand hat das Hilfsskript am 2026-12-20 gefüllt, siehe [[Version-0.8.0]]). Die öffentliche Seite hat keine Schritte, sie kommen über die Anmeldung.
- [ ] Wie groß ist die Sammlung „Fürth“, und soll sie komplett oder schrittweise importiert werden?

**Zuordnung: weitere Ideen aus der Prüfung vom 2026-10-28**

- [ ] Startliste für Synonyme aus Österreich und der Schweiz (Cookidoo AT/CH) als mitgelieferte Namen: Schlagobers → Sahne, Paradeiser → Tomaten, Germ → Hefe, Faschiertes → Hackfleisch, Melanzani → Aubergine, Erdäpfel → Kartoffeln, Eidotter → Eigelb, Porree → Lauch, Pouletbrüstchen → Hähnchenbrust (14 Namen, 19 Zeilen)
- [ ] Zeilenparser: Zusätze wie „zum Einfetten“, „zum Schlagen“, „etwas“ in die Notiz; „4 frische, scharfe Bratwürstchen“ ergibt bisher den Namen „frische“
- [ ] Zuordnen-Seite nach Nutzen sortieren: zuerst Namen aus genutzten Rezepten (Favorit, geplant, gegessen) und aus Rezepten, denen nur noch 1–2 Zeilen fehlen (76 Rezepte); 209 offene Namen kommen nur in einer Zeile vor

**Wünsche vom 2026-10-28**

Vor der Umsetzung je Punkt die offenen Fragen klären.

- [x] **Cookidoo-Kalender synchronisieren** (umgesetzt in 0.5.0, 2026-11-13): Knopf „⇄ Cookidoo“ im Plan mit Vorschau, Abgleich in beide Richtungen über die Cookidoo-ID, unbekannte Rezepte werden von ihrer Rezeptseite geladen. Anmeldung per OAuth, nur Tokens gespeichert (kein Passwort in den Optionen). Plan, Abgleichsregeln, Pi-Test und Sicherheitsprüfung in [[Cookidoo-Sync]], Datenströme in [[Cookidoo-API-Architektur]].
- [x] **REWE-ID an eigenen Lebensmitteln** (umgesetzt in 0.4.14 als `food.rewe_id`, siehe „Offene Punkte“ oben): Lebensmittel, die nicht aus BLS stammen, bekommen auf ihrer Seite ein aufklappbares Feld für die REWE-Artikelnummer. Offene Fragen: Wofür wird sie genutzt (Link zur Produktseite, Abgleich in `tools/rewe_fetch.py`, Erkennen beim Import)? Eigenes Feld an `food` (Migration) oder bei `source = rewe` die vorhandene Quell-ID?
- [x] **Heute und Ziele je HA-Benutzer** (umgesetzt 0.5.11 bis 0.5.13, siehe „Benutzer, Rollen und Zugriff je Port“ und [[Version-0.6.0]]): „Heute“ (Tagebuch) und Kalorienziele gelten je angemeldetem Home-Assistant-Benutzer; Plan, Rezepte und Lebensmittel bleiben für alle gleich. Ansätze: Über Ingress setzt Home Assistant die Kopfzeilen `X-Remote-User-Id` und `X-Remote-User-Name`, die Vollbild-App kennt den Benutzer aus der OAuth-Anmeldung. `diary_entry` bekommt eine Benutzer-ID (Migration, bestehende Einträge gehören dem bisherigen Benutzer). Die Ziele liegen bisher als Add-on-Optionen vor (Regel 6, K7); je Benutzer braucht es eine Tabelle `goal` mit Benutzer-ID, Regel 6 ist dafür anzupassen. Offene Frage: Wie wird ein Benutzer ohne Eintrag behandelt (Vorgabewerte aus den Optionen)?

## Quellen

- BLS 4.0, Lizenz CC BY 4.0, Herausgeber Max Rubner-Institut: https://blsdb.de/download
- Open Food Facts: https://world.openfoodfacts.org
