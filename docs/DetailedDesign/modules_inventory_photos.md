# `modules/inventory/photos.py` – Fotos des Kellerinventars

Quelle: [modules/inventory/photos.py](../../tellerplan/app/modules/inventory/photos.py)

## Zweck

Macht aus einem hochgeladenen Bild ein Foto, das sich ablegen lässt: prüfen, aufrecht drehen, verkleinern, als JPEG ohne Metadaten speichern. Außerdem legt die Datei Fotos ab und löscht sie wieder. Aufgerufen wird sie aus [web_pages_inventory_edit](web_pages_inventory_edit.md). Die Datei kennt weder Datenbank noch HTTP; sie arbeitet nur mit Bytes und Pfaden.

Ablage: ein Ordner `inventory_photos/` neben der Datenbank (`Settings.inventory_photo_dir`), damit die Fotos in den Backups von Home Assistant stecken. Dateiname ist die ID des Gegenstands: `<id>.jpg`.

## Klassen

```mermaid
classDiagram
    ValueError <|-- PhotoError
    class PhotoError {
        Meldung für die Oberfläche
    }
```

`PhotoError` ist eine `ValueError` mit einem Text, der direkt im Formular angezeigt wird („Das Bild ist zu groß.“).

## Konstanten

| Name | Wert | Bedeutung |
|---|---|---|
| `JPEG_QUALITY` | 85 | Qualität beim Speichern |
| `MAX_SOURCE_PIXELS` | 80 000 000 | Schutz vor riesigen Bildern (Dekompressionsbombe); ein iPhone-Foto hat etwa 24 MP |
| `PHOTO_SUFFIX` | `.jpg` | Endung aller abgelegten Fotos |

Die Kantenlänge (`max_px`) ist keine Konstante; sie kommt als Option `inventory_photo_max_px` (Vorgabe 1600) über `settings.py`.

## Funktionen

| Funktion | Zweck |
|---|---|
| `prepare_photo(content, max_px)` | Bytes eines hochgeladenen Bildes → aufrechtes, verkleinertes JPEG ohne Metadaten |
| `photo_name(item_id)` | Dateiname `<id>.jpg` |
| `save_photo(photo_dir, item_id, jpeg)` | Foto atomar ablegen, Dateinamen zurückgeben |
| `delete_photo(photo_dir, name)` | Foto löschen, falls ein Name da ist; fehlt die Datei, ist das kein Fehler |

## Aufrufkette

```mermaid
flowchart TD
    R["_read_photo (inventory_edit)"] --> P["prepare_photo(content, max_px)"]
    P -- "JPEG-Bytes / PhotoError" --> R
    S["_store_photo (inventory_edit)"] --> SV["save_photo(dir, id, jpeg)"]
    SV --> N["photo_name(id)"]
    N -- "'id.jpg'" --> SV
    SV --> W["files.write_bytes_atomic"]
    W -. "schreibt" .-> FS[("inventory_photos/id.jpg")]
    SV -- "Dateiname" --> S
    U["item_update / item_delete"] --> D["delete_photo(dir, name)"]
    D -. "löscht" .-> FS
```

## `prepare_photo`

Läuft vollständig im Speicher (`io.BytesIO`), also ohne temporäre Datei; in C wäre das ein Puffer statt eines `FILE*`.

1. **Öffnen:** `Image.open` liest zuerst nur den Kopf. Größe prüfen: Breite × Höhe über `MAX_SOURCE_PIXELS` → `PhotoError`, bevor die Pixel dekodiert werden.
2. **Aufrecht drehen:** `ImageOps.exif_transpose`. Das iPhone speichert die Pixel immer in Sensorausrichtung und schreibt die Drehung nur als EXIF-Feld „Orientation“ dazu. Ohne diesen Schritt läge ein Hochkant-Foto nach dem Entfernen der Metadaten quer.
3. **`convert("RGB")`:** Entfernt einen Alphakanal oder eine Palette, denn JPEG kennt nur RGB.
4. **`thumbnail((max_px, max_px))`:** Verkleinert, bis die lange Seite höchstens `max_px` misst, mit erhaltenem Seitenverhältnis. Kleinere Bilder werden nicht vergrößert. Beispiel: 4032 × 3024 mit `max_px=1600` → 1600 × 1200.
5. **Speichern:** JPEG mit Qualität 85 und `optimize=True`. EXIF wird nicht übernommen, deshalb landen Ort und Gerät nicht in der Ablage.

Kann Pillow das Bild nicht lesen (`UnidentifiedImageError`, `DecompressionBombError`, `OSError`), wird daraus ein `PhotoError` mit dem Hinweis „bitte ein Foto wählen“. Das entspricht einem `catch`, der Bibliotheksfehler in eine eigene Fehlerklasse übersetzt, damit der Aufrufer nur einen Typ fangen muss.

## `save_photo` und `delete_photo`

`save_photo` legt den Ordner bei Bedarf an und schreibt über `files.write_bytes_atomic`: zuerst `<id>.jpg.tmp`, dann `fsync`, dann `os.replace`. Ein Absturz mitten im Schreiben hinterlässt damit nie ein halbes Foto. Ein vorhandenes Foto desselben Gegenstands wird ersetzt, denn der Name hängt nur an der ID.

`delete_photo` tut bei leerem Namen nichts und ignoriert eine fehlende Datei (`missing_ok=True`).
