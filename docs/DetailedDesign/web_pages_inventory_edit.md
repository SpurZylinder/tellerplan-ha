# `web/pages/inventory_edit.py` – Keller pflegen

Quelle: [web/pages/inventory_edit.py](../../tellerplan/app/web/pages/inventory_edit.py)

## Zweck

FastAPI-Router unter `/keller` mit den Formularen zum Pflegen des Kellerinventars: Gegenstände anlegen, ändern, löschen, Vorrat ±1, „geprüft“; Kisten und Regale anlegen, ändern, löschen. Dazu gehört der **Foto-Upload vom iPhone**. Die Datei liest Formulare, ruft die Fachlogik in `modules/inventory/service.py` und die Bildverarbeitung in [modules_inventory_photos](modules_inventory_photos.md), committet und leitet zurück.

Rechte: Gegenstände pflegen und Fotos hochladen darf jeder freigegebene Benutzer. Löschen sowie Kisten und Regale anlegen nur Verwalter (`require_admin`). Nur Verwalter dürfen das Kürzel einer Kiste ändern.

Nach dem Speichern geht es dorthin zurück, wo man herkam (Formularfeld `zurueck`): leer = Übersicht, `pruefen` = Übersicht mit Filter, `kiste:<id>` oder `regal:<id>`.

## Klassen

```mermaid
classDiagram
    class ItemForm {
        name: str
        quantity: str
        place: str
        parent_id: str
        link: str
        note: str
        important: bool
        needs_check: bool
        of(item) ItemForm$
        to_input() ItemInput
    }
    class ItemSubmission {
        form: ItemForm
        photo: UploadFile | None
        remove_photo: bool
        back: str
    }
    class PlaceForm {
        code: str
        name: str
        location: str
        shelf_id: str
    }
    ItemSubmission --> ItemForm
    ItemForm ..> ItemInput : to_input()
    ItemForm ..> StorageItem : of()
```

Alle drei sind `@dataclass(frozen=True)`, also unveränderliche Wertobjekte (wie ein `struct` mit `const`-Feldern).

| Klasse | Bedeutung |
|---|---|
| `ItemForm` | Eingaben als **Text**, damit sie bei einem Fehler unverändert wieder im Formular stehen. `to_input()` wandelt in das typisierte `ItemInput` des Service und wirft `InventoryError` bei ungültiger Anzahl. |
| `ItemSubmission` | Alles, was ein Formular für einen Gegenstand liefert: Textfelder, hochgeladenes Foto oder `None`, Kästchen „Foto entfernen“, Rücksprung. |
| `PlaceForm` | Eingaben des Formulars für Kiste oder Regal. |

`MAX_PHOTO_BYTES` = 25 MB begrenzt die Upload-Größe (iPhone-Fotos haben einige MB).

## Funktionen

| Funktion | Route | Zweck |
|---|---|---|
| `_back(request, back)` | – | Weiterleitung je nach `zurueck` |
| `_render_item(...)` | – | Formular `inventory/item_form.html` rendern, ggf. mit Fehlermeldung |
| `_read_item_form(request)` | – | Multipart-Formular lesen → `ItemSubmission` |
| `_read_photo(request, upload)` | – | Größe prüfen, Bild über `prepare_photo` aufbereiten |
| `_store_photo(request, session, item, jpeg, remove)` | – | Foto ablegen oder austragen; liefert Dateien, die nach dem Commit gelöscht werden |
| `item_new` | `GET /keller/neu` | leeres Formular, Ort ggf. vom Behälter (`?in=`) |
| `item_create` | `POST /keller/neu` | Gegenstand anlegen, mit Foto |
| `container_options` | `GET /keller/behaelter` | HTMX: Auswahl „liegt in“ für den gewählten Ort |
| `_item_or_404` | – | Gegenstand laden oder 404 |
| `item_edit` | `GET /keller/objekt/{id}` | Formular zum Ändern |
| `item_update` | `POST /keller/objekt/{id}` | Gegenstand ändern, Foto ersetzen oder entfernen |
| `item_delete` | `POST /keller/objekt/{id}/loeschen` | löschen (Verwalter), Foto danach entfernen |
| `item_quantity` | `POST /keller/objekt/{id}/anzahl` | Vorrat ±1, nie unter 1 |
| `item_checked` | `POST /keller/objekt/{id}/geprueft` | Markierung „zu prüfen“ entfernen |
| `_render_place`, `_place_form` | – | Formular für Kiste/Regal |
| `box_new`, `box_create` | `/keller/neue-kiste` | Kiste anlegen (Verwalter) |
| `_box_or_404`, `box_edit`, `box_update`, `box_delete` | `/keller/kiste/{id}/…` | Kiste ändern, löschen |
| `shelf_new`, `shelf_create` | `/keller/neues-regal` | Regal anlegen (Verwalter) |
| `_shelf_or_404`, `shelf_edit`, `shelf_update`, `shelf_delete` | `/keller/regal/{id}/…` | Regal ändern, löschen (Verwalter) |
| `_is_admin(request)` | – | Ist der angemeldete Benutzer Verwalter? |

## Aufrufkette: Gegenstand mit Foto speichern

```mermaid
flowchart TD
    C["item_create / item_update"] --> F["_read_item_form(request)"]
    F -- "ItemSubmission" --> C
    C --> RP["_read_photo(request, upload)"]
    RP --> PP["photos.prepare_photo"]
    PP -- "JPEG-Bytes" --> RP
    RP -- "bytes | None / PhotoError" --> C
    C --> SVC["service.create_item / update_item"]
    SVC -. "schreibt" .-> DB[("SQLite: storage_item")]
    C --> SP["_store_photo(...)"]
    SP --> SAVE["photos.save_photo"]
    SAVE -. "schreibt" .-> FS[("inventory_photos/id.jpg")]
    SP --> SET["service.set_photo"]
    SET -. "photo, updated_at" .-> DB
    SP -- "obsolete Dateien" --> C
    C --> COMMIT["session.commit()"]
    C --> DEL["photos.delete_photo (nur update, nach Commit)"]
    C -- "Weiterleitung über _back" --> B["Browser"]
    C -- "bei InventoryError / PhotoError: rollback, _render_item mit Fehler" --> B
```

## Foto vom iPhone: Kamera oder Mediathek

Die App öffnet die Kamera nicht selbst; dafür gibt es kein JavaScript. Das Formular in [item_form.html](../../tellerplan/app/web/templates/inventory/item_form.html) enthält ein gewöhnliches Dateifeld:

```html
<form method="post" enctype="multipart/form-data" action="…/keller/neu bzw. /keller/objekt/<id>">
  …
  <input class="input" type="file" name="foto" accept="image/*">
```

- `type="file"` ist ein normales Upload-Feld.
- `accept="image/*"` lässt nur Bilder zu. Safari auf iOS zeigt deshalb beim Antippen sein eigenes Menü **Fotomediathek / Foto aufnehmen / Datei auswählen**. Dieses Menü kommt von iOS, nicht von der App.
- Das Attribut `capture` fehlt absichtlich. Mit `capture="environment"` öffnete sich sofort die Rückkamera, und die Mediathek wäre nicht mehr erreichbar.
- `enctype="multipart/form-data"` sorgt dafür, dass die Bilddaten als eigener Teil des Formulars mitgehen und nicht nur der Dateiname.

Vergleich mit C/C++: kein Kamera-API-Aufruf, sondern nur „ich möchte eine Bilddatei“, ähnlich einem Dateiauswahldialog. Das Betriebssystem liefert die Datei; der Server merkt nicht, ob sie von der Kamera oder aus der Mediathek kommt.

Übertragen wird das Foto erst beim Tippen auf **Speichern**, zusammen mit allen anderen Feldern in **einem** POST. Einen eigenen Upload-Endpunkt gibt es nicht.

```mermaid
sequenceDiagram
    participant U as iPhone (Safari)
    participant H as item_create / item_update
    participant P as photos.py
    participant DB as SQLite
    participant FS as inventory_photos/

    U->>U: Dateifeld antippen, iOS-Menü, Foto aufnehmen oder wählen
    U->>H: POST multipart (name, anzahl, …, foto=Datei)
    H->>H: _read_item_form, dann _read_photo (max. 25 MB)
    H->>P: prepare_photo(bytes, inventory_photo_max_px)
    P-->>H: JPEG (gedreht, verkleinert, ohne EXIF)
    H->>DB: create_item / update_item
    H->>P: save_photo(dir, id, jpeg)
    P->>FS: id.jpg atomar schreiben
    H->>DB: set_photo(item, "id.jpg")
    H->>DB: commit
    H-->>U: Weiterleitung zurück (Kiste, Regal, Übersicht)
```

## `_read_item_form`

`await request.form()` zerlegt den Multipart-Body. Die Textfelder (`name`, `anzahl`, `ort`, `in`, `link`, `notiz`) werden zu `str`. `foto` zählt nur als Foto, wenn es ein Starlette-`UploadFile` **mit Dateinamen** ist; ein leeres Dateifeld schickt einen Teil ohne Namen und ergibt `None`. Kästchen (`wichtig`, `pruefen`, `foto_entfernen`) gelten als gesetzt, sobald der Schlüssel im Formular vorkommt.

Das Formular wird von Hand gelesen statt über FastAPI-Parameter, weil `in` in Python ein Schlüsselwort ist und Foto und Textfelder zusammen in einem Objekt landen sollen.

## `_read_photo`

Liest höchstens `MAX_PHOTO_BYTES + 1` Bytes. Kommt mehr an, war die Datei zu groß, und es gibt einen `PhotoError`. Das ist derselbe Trick wie `read(buf, sizeof(buf) + 1)` in C: einen Überlauf erkennen, ohne die Größe vorher zu kennen. Danach bereitet `prepare_photo` das Bild auf, mit der Kantenlänge aus `settings.inventory_photo_max_px`.

**Reihenfolge in `item_create` und `item_update`:** Das Foto wird geprüft, **bevor** etwas in die Datenbank geht. Ein unlesbares Bild legt also keinen halben Gegenstand an. Im Fehlerfall gibt es `rollback` und das Formular erscheint wieder mit Meldung; die Eingaben bleiben stehen, weil `ItemForm` sie als Text hält.

## `_store_photo`

- Neues Foto: `save_photo` schreibt `<id>.jpg`, `set_photo` trägt den Namen in `StorageItem.photo` ein und setzt `updated_at`. Rückgabe: leere Liste.
- „Foto entfernen“ ohne neues Foto: `photo` wird leer, der alte Dateiname kommt zurück.
- Der Aufrufer löscht zurückgegebene Dateien **erst nach** dem Commit. Scheitert der Commit, bleibt das Foto erhalten, auf das die Datenbank noch zeigt.

## Anzeige der Fotos (andere Dateien)

- `GET /keller/fotos/{photo}` in [web/pages/inventory.py](../../tellerplan/app/web/pages/inventory.py) liefert die Datei aus. Es prüft den Namen gegen `PHOTO_PATTERN`, damit kein Pfad wie `../` durchkommt.
- Das Makro `photo_url` in `inventory/_macros.html` hängt `?v=<updated_at>` an. Nach einem neuen Foto lädt Safari darum das neue Bild statt der zwischengespeicherten Fassung.
- [keller.js](../../tellerplan/app/web/static/keller.js) öffnet Fotos (`a[data-photo]`) in einem `<dialog>`-Overlay. In der Vollbild-App gibt es kein „Zurück“, und die Seite soll stehen bleiben.

## Übrige Routen

Kisten und Regale folgen demselben Muster: Formular als `PlaceForm`, Service-Aufruf, bei `InventoryError` rollback und Formular mit Meldung, sonst commit und Weiterleitung. `item_quantity` erlaubt nur `delta` ±1; unter 1 lehnt der Service ab, die Seite bleibt dann unverändert. `item_delete` merkt sich den Fotonamen vor dem Löschen und entfernt die Datei nach dem Commit.
