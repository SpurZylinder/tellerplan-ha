# Detailed Design

Eine Seite je Quelldatei der App (`tellerplan/app/`). Jede Seite erklärt, wozu die Datei da ist, welche Funktionen sie hat und wer wen aufruft. Entstanden sind die Seiten aus Fragen zum Code; wo jemand nachgefragt hat, steht die ausführliche Antwort bei der Funktion.

## Einordnung

```mermaid
flowchart LR
    Browser["Browser (iPhone-Safari)"] -- "HTML-Formular, multipart" --> Pages["web/pages/*"]
    Pages --> Modules["modules/inventory/*"]
    Modules --> DB[("SQLite")]
    Modules --> FS[("inventory_photos/")]
    Pages -- "Jinja-Templates" --> Browser
```

`web/pages` nimmt Anfragen an und rendert Seiten, `modules/inventory` enthält Fachlogik, Datenzugriff und Bildverarbeitung. Die Abhängigkeit geht nur von `web` nach `modules`.

## Seiten

| Seite | Quelldatei | Inhalt |
|---|---|---|
| [web_pages_inventory_edit](web_pages_inventory_edit.md) | `web/pages/inventory_edit.py` | Keller pflegen: Formulare für Gegenstände, Kisten, Regale; Foto-Upload vom iPhone |
| [modules_inventory_photos](modules_inventory_photos.md) | `modules/inventory/photos.py` | Fotos prüfen, drehen, verkleinern, ablegen, löschen |

## Konventionen

- Dateiname: Pfad unterhalb von `tellerplan/app/`, `/` wird zu `_`, ohne Endung (`web/pages/inventory_edit.py` → `web_pages_inventory_edit.md`).
- Alle Diagramme in Mermaid.
- Links zeigen auf Dateien und Überschriften, nie auf Zeilennummern.
- Beschrieben wird der Code, wie er ist. Auffälligkeiten stehen im [[Versionsplan]] als Befund, nicht hier.
