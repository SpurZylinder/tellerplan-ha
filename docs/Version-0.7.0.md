# Version 0.7.0 – Kellerinventar

**Veröffentlicht am 2026-12-19.** Test auf dem Pi bestanden (Punkt 6 entfällt mit den QR-Etiketten, jetzt 0.14.0), Befund K28 per Entscheidung nach 0.9.0 verschoben ([[Versionsplan#0.9.0 – 3D-Ansicht des Kellerabteils]]), alle anderen Befunde behoben.

Plan vom 2026-11-29. Rahmen und Regel für Befunde: [[Versionsplan]]. Aufbau wie bei [[Version-0.6.0]]: Jeder Schritt ist für sich lauffähig, mit Tests, und darf als **0.6.x** erscheinen. 0.7.0 wird erst gesetzt, wenn der Test auf dem Pi vollständig abgeschlossen ist. Begonnen wird erst nach dem Release von 0.6.0.

Grundlage war das Starterpaket unter `lager/`: Anforderungen und Datenmodell (seit 2026-12-04 in [[Kellerinventar]]), der bisherige Prototyp als Claude-Artifact und der Datenstand vom 2026-11-29 (8 Kisten, 153 Objekte, davon 43 in 7 Unterboxen, 11 Fotos; liegt weiter privat unter `lager/data/`). Die Architektur im Paket entstand ohne das Tellerplan-Repo und war nur „Plan B“. Es gilt der Aufbau von Tellerplan.

## Ziel

- Im Tellerplan gibt es einen Bereich **„Keller“**. Er zeigt alle Kisten mit ihren Gegenständen, verschachtelt nach Unterboxen.
- Eine **Suche** findet sofort beim Tippen, in welcher Kiste und welcher Unterbox etwas liegt. Groß- und Kleinschreibung sowie Umlaute spielen keine Rolle (`kuhl` findet „Kühlakkus“), der Weg wird angezeigt (Kiste › Unterbox › Objekt).
- Jede Kiste hat eine **feste Adresse** (`/keller/kiste/<id>`). ~~Ein QR-Etikett an der Kiste öffnet direkt deren Ansicht.~~ Die QR-Etiketten kommen erst mit 0.14.0 (Entscheidung 2026-12-19).
- Gegenstände und Kisten lassen sich **am Handy pflegen**, auch mit Foto.
- Der Bestand aus dem Prototyp wird **einmal übernommen**. Ein Export dient als Sicherung.

## Abgleich mit Tellerplan (statt „Plan B“ aus dem Paket)

| Paket (Annahme) | Tellerplan (gilt) |
| --- | --- |
| Eigener Container oder Add-on | Teil des bestehenden Add-ons: ein Repo, eine App, eine Datenbank (Regel 7) |
| Python 3.12, sqlite3/SQLModel | Python 3.14, SQLAlchemy 2, Alembic (jede Schemaänderung als Migration) |
| Statisches Frontend nach Vorlage | Jinja und HTMX, Vanilla JS für die Suche, kein Frontend-Build; Design-Tokens aus `tokens.css` |
| API `/api/keller/…` | Seiten unter `/keller/…`; JSON-API nur, wo nötig, unter `/api/v1/inventory/…` |
| Tabellen `kiste`, `objekt` | Englische Bezeichner: `storage_box`, `storage_item` (Spalten englisch). Das Austauschformat `inventar.json` behält die deutschen Feldnamen. |
| Konfiguration über Umgebungsvariablen | Über `settings.py` aus `options.json` (Regel 6), z. B. feste Adresse für QR-Etiketten, Fotogröße |
| Auth: nur Heimnetz | Zugriff wie bei Tellerplan: Ingress, Vollbild-App mit Anmeldung über Home Assistant, Rollen aus 0.6.0 |
| Multi-Arch-Image | Nur `aarch64` (Raspberry Pi), wie bisher |

## Entscheidungen

Punkte 2, 5 und 7 sind mit Fabian am 2026-11-29 entschieden. Die übrigen sind Vorschläge und werden vor dem jeweiligen Schritt bestätigt.

1. **Modul** `modules/inventory`. Für Kisten und Gegenstände braucht es keine Abhängigkeit zu den Modulen für Essen. Regel 7 bekommt einen eigenen Zweig. Für Lebensmittel im Regal siehe Punkt 7.
2. **Tab-Leiste (entschieden 2026-11-29):** „Keller“ wird der vierte Tab: Heute · Plan · Rezepte · Keller. Damit gilt die Festlegung vom 2026-10-25 (drei Einträge) nicht mehr.
3. **IDs sind stabil:** `storage_box.id` ist der Text-Schlüssel aus dem Export (`k01` …) und lässt sich nicht ändern, denn er steht auf gedruckten Etiketten. Die Objekt-IDs (`k01-kuehlakkus`) bleiben als Text-Schlüssel erhalten (Upsert beim Import). Neue Objekte bekommen einen Slug aus dem Namen, bei Kollision mit Zähler.
4. **Fotos** als Dateien unter `/data/inventory/photos/<objekt-id>.jpg` (von der HA-Sicherung mit `backup: cold` erfasst), lokal unter `dev/`. Beim Hochladen verkleinern (lange Seite höchstens N px, JPEG; Wert aus den Optionen). Neue Abhängigkeit: **Pillow**.
5. **Rollen (entschieden 2026-11-29)** (Ergänzung zur Tabelle in [[Version-0.6.0#Wer darf was (entschieden 2026-11-13)]]):

| Bereich | Benutzer | Verwalter |
| --- | --- | --- |
| Keller ansehen und suchen | ✅ | ✅ |
| Objekte anlegen, bearbeiten, verschieben, Foto | ✅ | ✅ |
| Objekte und Kisten löschen, Kisten anlegen | ❌ | ✅ |
| Import, Export, QR-Etiketten drucken (ab 0.14.0) | ❌ | ✅ |

6. **Privater Datenbestand:** Das Repo ist öffentlich ([[Sichtbarkeit]]). `lager/data/` (Export und Fotos) steht in `.gitignore` und kommt nie ins Repo. Der Import liest die Datei aus einem angegebenen Pfad oder über ein Hochladeformular. Die Doku und der Prototyp aus `lager/` wandern nach der Übernahme nach `docs/` bzw. werden entfernt.
7. **Regale (entschieden 2026-11-29):** Außer den Kisten gibt es im Keller Regale.
   - **Ein Regal hat mehrere Kisten.** Eine Kiste wird einem Regal zugeordnet, später und nicht zwingend: Die bestehenden Kisten aus dem Import haben zunächst kein Regal. Eigene Tabelle `storage_shelf` (`id` Text, stabil, `code`, `name`, `location`). Dazu kommt `storage_box.shelf_id`, leer bedeutet „keinem Regal zugeordnet“.
   - Gegenstände können **direkt im Regal** stehen, ohne Kiste, vor allem Lebensmittel als Vorrat. Ein Gegenstand liegt also entweder in einer Kiste oder direkt in einem Regal, genau eins von beiden.
   - Regale bekommen ebenfalls ein QR-Etikett (mit 0.14.0). Die Regalansicht zeigt ihre Kisten und die Gegenstände, die direkt darin stehen.
   - Wird eine Kiste einem anderen Regal zugeordnet, wandert ihr Inhalt mit, denn er hängt an der Kiste. Ein Regal lässt sich nur löschen, wenn es keine Kisten und keine Gegenstände mehr hat.
8. **Vorrat (entschieden 2026-11-29):** Der Bestand im Regal zählt immer **Packungen** (die vorhandene Spalte `quantity`). Gramm werden nicht erfasst, ein MHD auch nicht, das wäre zu viel Pflegeaufwand.
9. **Anbindung an Lebensmittel, Einkaufsliste und Bring (entschieden 2026-11-29):** nicht in 0.7.0, sondern mit dem Barcode-Import (0.13.0, siehe [[Versionsplan]]). 0.7.0 legt dafür nichts im Datenmodell an. Vorgesehene Richtung: `foods` ← `inventory` ← `shopping`. Die Einkaufsliste liest dann den Vorrat, `inventory` kennt die Einkaufsliste nicht.

## Schritte

### L1: Datenmodell (0.6.1)

- [x] Migration 0021: `storage_shelf` (`id` Text, `code` eindeutig, `name`, `location`), `storage_box` (`id` Text, `code` eindeutig, `name`, `location`, `shelf_id` leer = keinem Regal zugeordnet) und `storage_item` (`id` Text, `name`, `quantity` ≥ 1, im Regal = Packungen, `box_id` oder `shelf_id` (genau eins), `parent_id` leer = direkt in Kiste bzw. Regal, `link`, `note`, `important`, `needs_check`, `photo`, `created_at`, `updated_at`). Entscheidungen 7 und 8.
- [x] `modules/inventory/service.py` mit den Regeln aus dem Datenmodell ([[Kellerinventar#Datenmodell (Austauschformat)]]): Ein Behälter liegt in derselben Kiste. Es gibt keine Zyklen (ein Objekt liegt nicht in sich selbst oder einem eigenen Nachfahren). Wird eine Unterbox in eine andere Kiste verschoben, wandert ihr Inhalt mit. Eine Unterbox mit Inhalt und eine Kiste mit Inhalt lassen sich nicht löschen. `link` nur mit `https://`. Dazu die Regeln für Regale: Ein Gegenstand liegt in genau einer Kiste oder einem Regal. Eine Kiste lässt sich einem Regal zuordnen und wieder lösen. Ein Regal lässt sich nur löschen, wenn es leer ist.
- [x] Tests: Verschachtelung, Zyklen, Verschieben mit Inhalt, Löschen nur leer, Anzahl ≥ 1, Kiste einem Regal zuordnen, Gegenstand direkt im Regal, Gegenstand weder in Kiste noch Regal wird abgelehnt.

**Umgesetzt in 0.6.1 (2026-11-29):** `modules/inventory` (`models.py`, `service.py`), Migration 0021, `tests/test_inventory.py` (29 Tests). Ergänzungen zum Plan:

- Ein Gegenstand in einer Unterbox übernimmt deren Ort; ein abweichend angegebener Ort wird abgelehnt.
- „Genau eine Kiste oder ein Regal“ prüft auch die Datenbank (`ck_storage_item_one_place`), ebenso „Anzahl ≥ 1“.
- IDs: nur Kleinbuchstaben, Ziffern und Bindestrich. Neue IDs aus dem Namen mit Umschrift (`Kühlakkus` → `kuehlakkus`, bei Kollision `-2` …); IDs aus dem Export bleiben erhalten. Kürzel sind ohne Groß/klein eindeutig.
- Die Oberfläche gibt es noch nicht (L3, L4); 0.6.1 legt nur die Tabellen an.

### L2: Import und Export (0.6.1)

- [x] Import von `inventar.json` (`schema_version` 1) als Upsert per `id`, mehrfach ausführbar, inkl. Fotos. `bild_asset_id` wird ignoriert, `in = ""` wird zu `parent_id = NULL`. Zuerst als Skript (`scripts/import_inventory.py <json> <fotos>`), danach als Knopf in den Einstellungen (nur Verwalter).
- [x] Prüfung vor dem Schreiben: alle Referenzen (`kiste`, `in`, `foto`) gültig, sonst Abbruch mit Liste der Fehler, nichts geschrieben.
- [x] Export als ZIP (`inventar.json` im gleichen Format ohne `bild_asset_id`, dazu `fotos/`).
- [x] Tests: Erstimport mit einem kleinen, erfundenen Testbestand (nicht mit den echten Daten), zweiter Import ändert nichts, Export und Wieder-Import ergeben denselben Bestand, fehlerhafte Referenzen.

**Umgesetzt in 0.6.1 (2026-11-29):** `modules/inventory/exchange.py` (Format lesen, prüfen, einspielen, ausgeben), `modules/inventory/archive.py` (ZIP mit Fotos), `scripts/import_inventory.py`, Seite Einstellungen → „Kellerinventar sichern“ (`web/pages/inventory_admin.py`, nur Verwalter), `tests/test_inventory_exchange.py`. Probelauf mit dem echten Export vom 2026-11-29 gegen eine Wegwerf-Datenbank: 8 Kisten, 153 Objekte, 11 Fotos; zweiter Lauf alles „gleich“. Ergänzungen zum Plan:

- **Format 2** für den Export: zusätzlich `regale`, `kiste.regal` und `objekt.regal`. Format 1 (Claude-Artifact) wird weiter gelesen. Eine Datei im Format 1 lässt eine Regal-Zuordnung in Tellerplan unberührt.
- Gelesen wird ein ZIP aus dem Export oder eine `inventar.json` (das Skript nimmt die Fotos aus `fotos/` daneben). Fotos, auf die die Datei zeigt, müssen im ZIP oder schon in Tellerplan liegen, sonst wird nichts eingespielt.
- Ein leeres `foto` in der Datei lässt ein vorhandenes Foto stehen. Nichts wird gelöscht.
- Kürzel aus der Datei dürfen nicht schon einer anderen Kiste bzw. einem anderen Regal gehören. Verweise auf Regale und Kisten dürfen auch auf Einträge zeigen, die schon in Tellerplan stehen.
- Was nur in Tellerplan in einem importierten Behälter liegt, wandert mit, wenn der Behälter in der Datei den Ort wechselt.
- Grenzen beim Lesen eines ZIP: höchstens 2000 Einträge und 200 MB entpackt, Fotos nur als JPEG mit gültigem Namen; Pfade aus dem Archiv werden nie zum Schreiben benutzt. Hochladen bis 100 MB.
- Fotoordner: `inventory_photos/` neben der Datenbank (im Add-on `/data/inventory_photos`, Teil der HA-Sicherung), Pfad über `settings.inventory_photo_dir`.

### L3: Ansehen und Suchen (0.6.2)

- [x] Tab „Keller“ (siehe Entscheidung 2): Übersicht je Kiste mit Kürzel, Name, Standort, Anzahl der Objekte und Summe der Stückzahlen; Unterboxen eingerückt.
- [x] Suche oben, sofort beim Tippen (Vanilla JS über die geladene Liste, der Bestand ist klein): Name, Notiz, Kistenkürzel, Kistenname, Standort; Umlaute und Akzente egal; Treffer hervorgehoben; Weg bei Treffern in Unterboxen; Treffer auf eine Unterbox zeigt ihren Inhalt.
- [x] Regale: Übersicht nach Regal gruppiert (Kisten ohne Regal unter „Ohne Regal“), Regalansicht unter `/keller/regal/<id>` mit ihren Kisten und den Gegenständen direkt im Regal. Bei Treffern zeigt der Weg auch das Regal (Regal › Kiste › Unterbox › Objekt).
- [x] Filter-Chips je Kiste, Filter „Nur zu prüfen“.
- [x] Kistenansicht unter `/keller/kiste/<id>` und `/keller#<id>`. Markierungen: `wichtig` rot, `pruefen` dezent mit Fragezeichen.
- [x] Tests: Suche mit Umlauten (`kuhl`, `Kuehl`), Weg in Unterboxen, Kistenansicht, unbekannte Kiste (404).

**Umgesetzt in 0.6.2 (2026-11-29):** `modules/inventory/views.py` (Baum, Weg, Zahlen je Kiste, Suche), `web/pages/inventory.py` mit `templates/inventory/`, `static/keller.js`, Filter `highlight` in `web/templating.py`, Tests in `tests/test_inventory_views.py`. Probelauf mit dem echten Bestand: Übersicht mit 11 Fotos in rund 130 ms, Suche unter 20 ms. Abweichungen und Ergänzungen zum Plan:

- **Suche auf dem Server statt Vanilla JS** (Entscheidung 2026-11-29): HTMX tauscht beim Tippen nur die Treffer aus, wie bei der Lebensmittelsuche. So gibt es die Suche (Akzente, Weg, Hervorhebung) nur einmal, sie ist mit pytest testbar und geht auch ohne JavaScript. Für den kleinen Bestand schnell genug.
- Neben Akzenten zählt auch die Umschrift nicht: „kuehl“ findet „Kühlakkus“. Durchsucht werden auch Kürzel, Name und Standort der Regale.
- Trifft die Suche eine Kiste oder ein Regal, erscheinen deren Gegenstände; liegt ein Treffer in einer Unterbox, die selbst trifft, erscheint er nur in deren Inhalt.
- Die Filter-Chips sind Links: Ein Chip wechselt den Filter und setzt die Suche zurück; mit Suchbegriff wird innerhalb des Filters gesucht.
- Alte Etiketten (`…#k01`): `keller.js` leitet von der Übersicht zur Kistenansicht weiter.
- Fotos: Vorschaubild in der Liste, groß in einem neuen Tab (`/keller/fotos/<name>`, nur gültige Dateinamen). Neues Farb-Token `--danger` für „wichtig“.
- Befund beim Probelauf mit echten Daten, vor dem Release behoben: Ein Gegenstand mit Foto brach die Seite (`url()` mit Parameter `name`); Test ergänzt.

### L4: Pflegen (0.6.4)

- [x] Objekt anlegen, bearbeiten, löschen: Name, Anzahl, Kiste, „liegt in“ (nur Unterboxen derselben Kiste zur Auswahl), Link, Notiz, wichtig, prüfen („geprüft“ entfernt die Markierung).
- [x] Foto am Handy aufnehmen oder hochladen (`<input type="file" accept="image/*" capture>`), verkleinern, Vorschaubild in der Liste, groß beim Antippen. Größen- und Typgrenze beim Hochladen.
- [x] Kiste anlegen, bearbeiten, löschen (nur Verwalter, nur wenn leer). Kiste einem Regal zuordnen (alle Benutzer, wie Verschieben).
- [x] Regal anlegen, bearbeiten, löschen (nur Verwalter, nur wenn leer). Vorrat im Regal: Anzahl Packungen schnell ändern (+/−).
- [x] Rollen nach Entscheidung 5, auf dem Server geprüft. CSRF-Schutz wie bei den übrigen Formularen (C-H).
- [x] Tests: alle Regeln über die Seiten, Rollen (Benutzer, Verwalter, gefälschte Kopfzeilen auf Port 8099), Foto zu groß oder kein Bild.

**Umgesetzt in 0.6.4 (2026-11-29):** `web/pages/inventory_edit.py` mit `templates/inventory/item_form.html`, `place_form.html`, `_container_options.html`; `modules/inventory/photos.py` (Pillow); Fachlogik ergänzt um `update_box`, `update_shelf`, `new_place_id`, `change_quantity`, `mark_checked`, `set_photo`; Option `inventory_photo_max_px` (Vorgabe 1600); Tests in `tests/test_inventory_edit.py`, Rollen in `tests/test_roles.py`. Probelauf mit einem echten Foto gegen die Wegwerf-Datenbank. Abweichungen und Ergänzungen zum Plan:

- **Foto:** `accept="image/*"` ohne `capture`, damit das iPhone Kamera und Mediathek anbietet. Das Bild wird nach EXIF gedreht und ohne Metadaten (kein Ort, kein Gerät) als JPEG gespeichert, Dateiname `<id>.jpg`; höchstens 25 MB beim Hochladen, höchstens 80 Megapixel. Ein ungültiges Bild legt nichts an. Fotoadresse mit `?v=`, damit nach einem neuen Foto kein altes aus dem Cache kommt. „Foto entfernen“ und Löschen des Gegenstands löschen auch die Datei.
- **„Liegt in“** bietet nur echte Unterboxen (Gegenstände, in denen schon etwas liegt) und den gewählten Behälter, nie den Gegenstand selbst oder seinen Inhalt; mit dem Wechsel des Orts lädt HTMX die Liste neu. Neue Unterboxen entstehen über „+ Gegenstand hinein“ auf der Seite des Gegenstands. Beim echten Bestand wären es sonst bis zu 23 Einträge je Kiste.
- **Kisten bearbeiten** dürfen alle (Name, Standort, Regal); das Kürzel ändern nur Verwalter, die ID (Adresse des Etiketts) bleibt immer. Neue Kisten und Regale bekommen ihre ID aus dem Kürzel (`K09` → `k09`).
- **Vorrat:** − und + direkt an Gegenständen im Regal; bei 1 ist „−“ gesperrt (leer heißt löschen). „✓ geprüft“ an jedem markierten Gegenstand, auch in der Liste „zu prüfen“.
- Nach dem Speichern geht es dorthin zurück, wo man herkam (Übersicht, „zu prüfen“, Kiste, Regal).

### ~~L5: QR-Etiketten~~ → 0.14.0

Aus 0.7.0 herausgenommen (Entscheidung 2026-12-19): Die QR-Etiketten kommen als eigene Version **0.14.0** nach dem Zugriff von außen (0.10.0), damit sie gleich die Adresse bekommen, die auch unterwegs funktioniert, und nur einmal gedruckt werden. Die Schritte stehen jetzt in [[Versionsplan#0.14.0 – QR-Etiketten für Kisten und Regale]]. Bis dahin öffnet man Kisten über Übersicht und Suche; die alten Etiketten zeigen weiter auf das Claude-Artifact.

### L6: Doku (0.6.x)

- [x] [[Architektur]]: Modul `inventory`, Datenmodell, Regel 7, Tab-Leiste.
- [x] `DOCS.md`: Keller, Import, neue Optionen (Etiketten erst mit 0.14.0).
- [x] CLAUDE.md: Struktur und Regel 7.
- [x] `lager/` aufgeräumt (2026-12-04): Anforderungen, Datenmodell und Etikett-Layout in [[Kellerinventar]], Konzeptbild fürs 3D-Regal nach `docs/assets/`, Prototyp, Paket-Architektur und Paket-`CLAUDE.md` entfernt. Nur `lager/data/` (privat, nicht im Git) bleibt.

## Test auf dem Pi

1. [x] Frischen Export aus dem Claude-Artifact holen und importieren. 8 Kisten, Objekte und Fotos sind vollständig da. Ein zweiter Import ändert nichts.
2. [x] Suche am iPhone: `kuhl` findet die Kühlakkus, Treffer in Unterboxen zeigen den Weg.
3. [x] Gegenstand mit Foto am iPhone im Keller anlegen, verschieben, bearbeiten.
4. [x] Unterbox in eine andere Kiste verschieben, der Inhalt geht mit.
4a. [x] Regal anlegen, Kisten zuordnen, Lebensmittel direkt ins Regal stellen und die Packungen ändern. Die Regalansicht zeigt beides.
5. [x] Nicht-Admin: kann suchen und Objekte pflegen, aber nichts löschen und nicht importieren.
6. ~~Etikett drucken, mit dem iPhone scannen, die Kiste öffnet sich (im Heimnetz).~~ Mit den QR-Etiketten nach 0.14.0 verschoben (2026-12-19).
7. [x] Sicherung über HA, wiederherstellen: Datenbank und Fotos sind da.
8. [x] Export als ZIP herunterladen und auf dem Rechner prüfen.

Pi-Test bestanden am 2026-12-19 (Punkte 1–5, 4a, 7 und 8; Punkt 6 entfällt mit den QR-Etiketten). K28 per Entscheidung nach 0.9.0 verschoben (unten).

Erst wenn alle Punkte erledigt sind: Doku und Release 0.7.0.

## Offene Fragen

- ~~Vierter Tab oder Zahnrad?~~ Vierter Tab (2026-11-29).
- ~~Rollen?~~ Wie in Entscheidung 5 (2026-11-29).
- ~~Adresse der Etiketten?~~ Bis 0.8.0 lokale IP mit Port 8099 (2026-11-29). Überholt: Die Etiketten kommen erst mit 0.14.0, nach dem Zugriff von außen (0.10.0), und bekommen gleich die Adresse von dort (2026-12-19).
- ~~Drucker~~ und ~~Neu drucken erst mit dem Zugriff von außen?~~ Ja: Die QR-Etiketten wandern nach 0.14.0, die Druckerfrage mit ihnen (2026-12-19).
- ~~Regale und Lebensmittel~~: Anbindung in 0.13.0, Bestand in Packungen, kein MHD (Entscheidungen 7–9, 2026-11-29).
- ~~Pflege bis zum Go-live weiter im Claude-Artifact?~~ Nein (2026-12-19): Der Bestand ist übernommen, gepflegt wird nur noch im Tellerplan. Das Claude-Artifact wird nicht mehr gepflegt.
- Eigene Etiketten für Unterboxen (z. B. K04-A): offene Frage in 0.14.0. Mehrere Fotos je Objekt: Idee für später („Nicht eingeplant“ im [[Versionsplan]])?

## Befunde

Neue Befunde nach dem Release von 0.6.0 kommen hierher (Regel 1 in [[Versionsplan#Regel für Befunde]]).

- [x] **K29 Import findet `inventar.json` in einem gepackten Ordner nicht** (gefunden 2026-11-29 beim Einspielen auf dem Pi, behoben 0.6.2): Packt man den Ordner `data` als ZIP, beginnt jeder Eintrag mit `data/`; der Import suchte nur ganz oben. Jetzt dürfen `inventar.json` und `fotos/` ganz oben oder gemeinsam in genau einem Ordner liegen; `__MACOSX/` wird übersprungen, mehrere `inventar.json` werden abgelehnt. Bestätigt mit dem echten Bestand als gepacktem Ordner. Dabei geprüft: Der Export aus Tellerplan auf dem Pi stimmt mit dem manuellen Backup überein (8 Kisten, 153 Objekte ohne Abweichung, 11 Fotos bytegleich).
- [x] **K30 Foto lässt sich in der Vollbild-App nicht schließen** (gefunden 2026-11-29 am iPhone mit 0.6.2, behoben 0.6.3): Ein Foto öffnete sich als eigene Seite ohne „Zurück“; Wischen führte zum Anfang der Keller-Seite statt zum Gegenstand. Jetzt öffnet es sich in einem Overlay (`<dialog>`) mit „✕ Schließen“, Tippen daneben schließt ebenfalls; die Seite bleibt an ihrer Stelle. Ohne JavaScript bleibt der Link aufs Bild.
- [x] **K31 Kisten in der Übersicht eingeklappt** (Wunsch 2026-11-29, umgesetzt 0.6.3): Bei „Alle“ sind die Kisten eingeklappt (Kopf mit Kürzel, Name, Anzahl), Antippen klappt auf, der Name führt zur Kistenansicht. Eine per Chip gewählte Kiste ist aufgeklappt. Welche Kisten aufgeklappt sind, merkt sich der Tab (`sessionStorage`), damit „Zurück“ den Stand wiederherstellt.
- [ ] ~~**K28 Entzug der Admin-Rolle nicht auf dem Pi getestet**~~ (aus 0.6.0 verschoben, Entscheidung 2026-11-29): Wird jemandem in Home Assistant die Admin-Rolle entzogen, soll die Einstellseite spätestens nach 30 Minuten zu sein (Punkt 8 im Pi-Test von [[Version-0.6.0]]). Durch Tests abgedeckt, live nicht geprüft. Risiko gering: wenige, bekannte Benutzer. Offenes Risiko; testen, wenn sich ein Rollenwechsel ohnehin ergibt. Vor dem Release 0.7.0 erneut entscheiden (Regel 3). **Nach 0.9.0 verschoben** (Entscheidung 2026-12-19): Solange Tellerplan nur im Heimnetz erreichbar ist, ist das Risiko gering. K28 muss aber erledigt sein, bevor die Arbeit am Zugriff von außen (0.10.0) beginnt; siehe [[Versionsplan#0.9.0 – 3D-Ansicht des Kellerabteils]].
