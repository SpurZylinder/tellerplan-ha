# Kellerinventar – Anforderungen und Datenmodell

Übernommen aus dem Starterpaket `lager/` vom 2026-11-29 (aufgeräumt 2026-12-04). Plan, Entscheidungen und Umsetzung stehen in [[Version-0.7.0]]; wo sich beide unterscheiden, gilt [[Version-0.7.0]]. Der Datenbestand (`lager/data/`) bleibt privat und lokal, er kommt nie ins Repo ([[Sichtbarkeit]]).

Die Architektur aus dem Paket („Plan B“ ohne Tellerplan) ist entfallen. Es gilt der Aufbau von Tellerplan, siehe [[Version-0.7.0#Abgleich mit Tellerplan (statt „Plan B“ aus dem Paket)]] und [[Architektur]].

## Ziel

Jederzeit herausfinden, **in welcher Kiste (und ggf. welcher Unterbox) ein Gegenstand liegt**, und neue Gegenstände schnell erfassen. Genutzt wird das vor allem am Handy im Keller: QR-Etikett scannen, suchen, Foto aufnehmen.

## Anforderungen (MVP)

1. **Übersicht** aller Kisten mit ihren Objekten, verschachtelt nach Unterboxen. Je Kiste: Kürzel (z. B. K04), Name, Standort, Anzahl Objekte und Summe der Stückzahlen.
2. **Suche** über ein Feld oben, sofort beim Tippen:
   - durchsucht Objektname, Notiz, Kistenkürzel, Kistenname, Standort
   - Groß-/Kleinschreibung und Akzente egal (`kuhl` findet „Kühlakkus“)
   - Trefferstelle hervorheben
   - Treffer in einer Unterbox: Weg mit anzeigen (Kiste › Unterbox › Objekt)
   - Treffer auf eine Unterbox: ihren ganzen Inhalt mit anzeigen
3. **Filter nach Kiste** (Chips „Alle, K01, K02 …“).
4. **Kistenansicht per URL** `…#k01`: Diese Adresse steht in den gedruckten QR-Etiketten.
5. **Objekt anlegen, bearbeiten, löschen**: Name, Anzahl (≥ 1, Vorgabe 1), Kiste, „liegt in“ (Unterbox derselben Kiste oder direkt in der Kiste), Link, Notiz, Foto, Markierung „wichtig“.
   - Wird eine Unterbox in eine andere Kiste verschoben, wandert ihr Inhalt mit.
   - Eine Unterbox mit Inhalt lässt sich nicht löschen (erst leeren).
   - Ein Objekt liegt nie in sich selbst oder einem eigenen Nachfahren.
6. **Kiste anlegen, bearbeiten, löschen**: Kürzel, Name, Standort. Löschen nur, wenn leer.
7. **Fotos**: am Handy aufnehmen oder hochladen; Vorschaubild in der Liste, groß beim Antippen. Verkleinert speichern (z. B. höchstens 1600 px, JPEG).
8. **Markierungen**: `wichtig` deutlich (rot); `pruefen` dezent (Fragezeichen) für Einträge, bei denen das Diktat unklar war. Filter „Nur zu prüfen“, „geprüft“ entfernt die Markierung.
9. **Erstimport** von `inventar.json` mit Fotos, mehrfach ausführbar.
10. **Export** des ganzen Bestands als JSON im gleichen Format plus Fotos als ZIP, als Sicherung.

Nicht-funktional: mobil zuerst und mit einer Hand bedienbar, Hell und Dunkel; erste Liste im Heimnetz unter 1 s, Suche ohne spürbare Verzögerung; Daten (SQLite und Fotos) in der HA-Sicherung; kein Datenverlust bei Updates; Oberfläche auf Deutsch.

## Später

- **QR-Etiketten** drucken (eingeplant als 0.14.0, siehe [[Versionsplan]]), siehe [[#Etikett aus dem Prototyp]].
- Eigene Etiketten für Unterboxen (z. B. K04-A), mehrere Fotos je Objekt.
- Kategorien oder Tags (z. B. „Weihnachten“, „Werkzeug“) zusätzlich zur Kiste.
- IKEA-Link: Produktbild automatisch übernehmen (nur serverseitig, mit Cache).
- Ansicht „Zuletzt geändert“, Änderungsverlauf.
- Home Assistant: Sensor „Anzahl Objekte“, Suche per Assist („Wo sind die Ausstecher?“).
- **3D-Darstellung der Regale** (eingeplant als 0.9.0), siehe [[#Konzept 3D-Regal]].

## Datenmodell (Austauschformat)

In Tellerplan heißen die Tabellen `storage_shelf`, `storage_box` und `storage_item` mit englischen Spalten ([[Version-0.7.0#L1: Datenmodell (0.6.1)]]). Das Austauschformat `inventar.json` behält die deutschen Feldnamen.

Unterboxen sind normale Objekte, in denen andere Objekte liegen (Selbstreferenz über `in`). Abgeleitet und nicht gespeichert: „ist Unterbox“ (hat Inhalt) und der Weg (Kette der `in`-Eltern).

**Kiste**

| Feld | Typ | Regeln |
| --- | --- | --- |
| `id` | Text | Schlüssel, klein, z. B. `k01`. **Stabil**, steht im QR-Code. |
| `code` | Text | Kürzel zur Anzeige, z. B. `K01`, eindeutig |
| `name` | Text | z. B. „Küche & Backen“ |
| `ort` | Text | Standort im Keller, darf leer sein |

**Objekt**

| Feld | Typ | Regeln |
| --- | --- | --- |
| `id` | Text | Schlüssel, Schema `<kisten-id>-<slug>`, z. B. `k01-kuehlakkus`. Bleibt beim Verschieben gleich; das Präfix ist nur historisch. |
| `name` | Text | Pflicht |
| `anzahl` | Zahl | ≥ 1, Vorgabe 1 |
| `kiste` | Text | Verweis auf Kiste, Pflicht |
| `in` | Text | Verweis auf Objekt oder `""` = direkt in der Kiste. Der Behälter liegt in **derselben Kiste**, keine Zyklen. |
| `link` | Text | optional, nur `https://` (meist IKEA) |
| `notiz` | Text | optional, Freitext (Maße, Artikelnummern, Hinweise) |
| `wichtig` | ja/nein | rot hervorheben |
| `pruefen` | ja/nein | Eintrag unsicher (diktiert) |
| `foto` | Text | relativer Pfad, z. B. `fotos/k06-osram-h7.jpg`, oder `""` |
| `bild_asset_id` | Text | nur historisch (Claude-Artifact), beim Import ignoriert |

Format 1 (aus dem Claude-Artifact):

```json
{
  "schema_version": 1,
  "exportiert_am": "2026-11-29",
  "quelle": "Claude-Artifact Kellerinventar (Phase 1)",
  "kisten":  [{ "id": "k01", "code": "K01", "name": "Küche & Backen", "ort": "" }],
  "objekte": [{ "id": "k06-osram-h7", "name": "…", "anzahl": 1, "kiste": "k06", "in": "",
                "link": "", "notiz": "…", "wichtig": false, "pruefen": false,
                "foto": "fotos/k06-osram-h7.jpg", "bild_asset_id": "…" }]
}
```

Tellerplan schreibt beim Export Format 2 (zusätzlich `regale`, `kiste.regal`, `objekt.regal`, ohne `bild_asset_id`) und liest beide, siehe [[Version-0.7.0#L2: Import und Export (0.6.1)]].

Datenstand im Export vom 2026-11-29: 8 Kisten (K01–K08), 153 Objekte, davon 43 in 7 Unterboxen, 11 Fotos (alle in K06), 3 mit Link, 5 „wichtig“, 17 „prüfen“.

## Etikett aus dem Prototyp

Der Prototyp (Claude-Artifact, Funktion `drawLabel`) zeichnete die Etiketten so; Vorlage für die QR-Etiketten in 0.14.0 ([[Versionsplan]]):

- Querformat 2 : 1 (einzeln 1200 × 600 px), weißer Grund, gestrichelter grauer Rand zum Ausschneiden.
- Links der QR-Code (Fehlerkorrektur M, ein Modul Ruhezone), so hoch wie das Etikett abzüglich Rand (7 % der Höhe).
- Rechts daneben: das Kürzel sehr groß (34 % der Höhe, fett, Schablonenschrift „Big Shoulders Stencil Display“, verkleinert bis es passt), darunter der Name (7,5 % der Höhe, höchstens drei Zeilen), darunter grau der Standort.
- Unten rechts klein: „Scannen: Inhalt ansehen & bearbeiten“.
- Bogen: A4 bei 300 dpi, 2 Spalten × 5 Reihen, je etwa 9 × 5,2 cm.
- Adresse im QR-Code: `<Basis-URL>#<kisten-id>`. Die alten Etiketten zeigen auf das Claude-Artifact.

## Konzept 3D-Regal

Skizze eines Kellerregals als Vorlage für die 3D-Ansicht des Kellerabteils (eingeplant als 0.9.0, siehe [[Versionsplan#0.9.0 – 3D-Ansicht des Kellerabteils]]): Metallregal mit zwei Feldern nebeneinander, mehreren Böden je Feld und Kreuzstreben an den Seiten.

![[regal-3d-konzept.png]]
