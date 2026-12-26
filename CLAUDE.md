# CLAUDE.md – Tellerplan

Tellerplan ist eine selbst gehostete Kalorien- und Rezept-App für einen Haushalt (Tagebuch und Ziele je Home-Assistant-Benutzer).
Sie läuft als Home-Assistant-Add-on auf einem Raspberry Pi.
Die vollständige Architektur steht in `docs/Architektur.md`. Lies sie vor jeder größeren Änderung.

## Sprache

- Dokumentation, Commit-Messages, UI-Texte und Kommentare: **Deutsch**
- Bezeichner im Code (Module, Klassen, Funktionen, Tabellen, Spalten): **Englisch**

## Unverrückbare Regeln

1. **Nährwerte existieren nur an `food`** (pro 100 g). Rezepte, Plan und Tagebuch speichern keine eigenen Nährwertfelder. Einzige Ausnahme: `recipe_reference` hält Vergleichswerte der Quelle, die nur angezeigt und nie gerechnet werden.
2. **Importer liefern nie Nährwerte.** Ein Import erzeugt nur Titel, Standardportionen, Quell-Link, Quell-ID, rohe Zutatenzeilen und Kochschritte. Nährwertangaben der Quelle (Cookidoo, Chefkoch …) fließen nie in die Rechnung; sie dürfen nur als Vergleichswert (`recipe_reference`) mitkommen. Kochschritte setzt ein Import nur in ein Rezept, das noch keine hat; beim Kochen überarbeitete Schritte überschreibt er nie.
3. **Nur `modules/nutrition` rechnet Nährwerte.** Alle anderen Module fragen es.
4. **`diary_entry` speichert einen Nährwert-Snapshot.** Spätere Rezeptänderungen dürfen vergangene Tage nicht verändern.
5. **Portionen:** Rezept = Standardportionen; `plan_entry` = Rezept an einem Tag mit geplanten Portionen (Vorgabe: Standardportionen; keine Mahlzeit); `diary_entry` = gegessene Portionen. Nur das Tagebuch zählt für die Tageswerte, eingetragen wird nur auf der Seite „Heute“ (auch für andere Tage, z. B. zum Nachtragen), nie im Plan.
6. **Zentrale Parameter:** Alle konfigurierbaren Werte (Vorgabeziele für kcal und Makros, Mahlzeitnamen, API-Token, DB-Pfad) kommen ausschließlich über `app/settings.py` aus `options.json`. Einzige Ausnahme: die eigenen Tagesziele je Benutzer stehen in der Datenbank (`goal`, `modules/users/goals.py`); ohne eigene gelten die Vorgabeziele. Keine verstreuten Konstanten oder Magic Numbers im Code.
7. **Ein Repo, eine App, eine Datenbank.** Modulgrenzen einhalten, keine Querimporte an der Abhängigkeitsrichtung vorbei:
   `foods` ← `nutrition` ← `recipes` ← `importers`, `recipes` ← `planner`, (`recipes`, `planner`) ← `shopping`, (`nutrition`, `recipes`, `planner`, `users`) ← `diary`; `inventory` (Kellerinventar) steht für sich
   Direkte Importe weiter links stehender Module sind erlaubt (z. B. `importers` → `foods`, `planner` → `nutrition`), nie umgekehrt.

## Stil

- Sauberer, wartbarer Code vor Cleverness; kleine Funktionen, Typannotationen überall
- Lieber ein einfacher, lesbarer Weg als ein generisches Framework
- Iterativ arbeiten: kleine, lauffähige Schritte, jeder mit Tests
- Jede Schemaänderung als Alembic-Migration, nie manuell an der DB

## Stack

- Python 3.14, FastAPI, SQLAlchemy 2, Alembic, SQLite, rapidfuzz, Pillow (Fotos im Keller)
- Jinja-Templates + HTMX, Vanilla JS für Ranking und Wochenplan, **kein Frontend-Build**
- Design-Tokens in `web/static/tokens.css` (aus dem Widget „Protein-Ranking Fürth“: Grün = Eiweiß, Orange = kcal, Hell/Dunkel, Bricolage Grotesque / IBM Plex)
- pytest, Ruff

## Struktur

```
tellerplan-ha/
├── repository.yaml            HA-Add-on-Repository
├── .github/workflows/         ci.yml (ruff + pytest), release.yml (arm64-Image → GHCR)
├── .obsidian/                 Obsidian-Einstellungen (Vault = Repo, sichtbar nur docs/)
├── docs/                      Projektdoku als Obsidian-Vault (Start.md, Architektur.md, Entwicklung.md)
├── dev/                       lokale options.json + DB (nicht im Git, Vorlage options.example.json)
├── tools/                     Skripte für den Rechner: bls_convert.py, bls_kinds.py, cookidoo_fetch.py, rewe_har_extract.py, rewe_fetch.py
└── tellerplan/                das Add-on
    ├── config.yaml            version = einzige Versionsquelle
    ├── Dockerfile · run.sh · DOCS.md
    └── app/
        ├── main.py · settings.py · db.py · migrate.py
        ├── clock.py           zentrale Uhr (Zeitzone aus TZ)
        ├── files.py           Dateien atomar schreiben (Optionen, Tokens)
        ├── security.py        Zugriff je Port (Ingress nur vom Proxy, 8099: API mit Token)
        ├── ha_auth.py         Anmeldung über Home Assistant (OAuth mit PKCE)
        ├── ha_users.py        Benutzerliste von Home Assistant (Freigabe, Rollen)
        ├── web_sessions.py    Sitzungen der Vollbild-App
        ├── supervisor.py      Aufrufe an die Supervisor-API (nur im Add-on)
        ├── cookidoo.py        Aufrufe an Cookidoo („Meine Woche“), Anmeldung über Tokens
        ├── chefkoch.py        Abruf einzelner Rezepte über die Chefkoch-API (ohne Anmeldung)
        ├── einfachbacken.py   Abruf einzelner Rezeptseiten von Einfach Backen
        ├── http_body.py       Antworten vollständig und mit Größengrenze lesen
        ├── serve.py           Add-on-Start: Sicherung vor Migrationen, Migration, beide Ports
        ├── modules/           foods · nutrition · recipes · importers · planner · shopping · diary · users · inventory
        ├── api/v1/            JSON-API (UI, Kurzbefehle, Skripte)
        ├── web/               templates/ · static/
        ├── data/              bls_4_0.csv (aus BLS 4.0, CC BY 4.0, Quelle nennen)
        ├── migrations/        0005 spielt BLS ein, 0006 Einkaufsname, 0007 Portionen im Plan, 0008 Einkaufsliste gesendet, 0009 Sitzungen, 0010 Zuordnung und Vergleichswerte, 0011 Grundzutaten, 0012 Barcode und Packung, 0013 Rezeptkategorien, 0014 toleranter Namensschlüssel, 0015 Cookidoo-Abgleich, 0016 REWE-Produktnummer, 0017 sieben Nährwerte im Tagebuch, 0018 Benutzer, 0019 Tagebuch je Benutzer, 0020 Ziele je Benutzer, 0021 Kellerinventar, 0022 Springform, 0023 BLS nur Zutaten
        ├── scripts/           seed_demo.py · import_inventory.py (Kellerinventar einspielen) · fetch_cookidoo_steps.py (Kochschritte nachholen)
        └── tests/
```

## Befehle

```bash
# Einrichten
cd tellerplan/app
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

# Starten (lokal, Auto-Reload)
TELLERPLAN_OPTIONS=../../dev/options.json uvicorn main:create_app --factory --reload --host 0.0.0.0 --port 8000

# Starten wie im Add-on (Backup, Migration, Ports 8000 und 8099)
TELLERPLAN_OPTIONS=../../dev/options.json python -m serve

# Demo-Set laden (Lebensmittel + Rezepte, mehrfach ausführbar)
TELLERPLAN_OPTIONS=../../dev/options.json python -m scripts.seed_demo

# Kochschritte für Cookidoo-Rezepte ohne Schritte nachholen (im Add-on per docker exec, siehe docs/Docker.md)
TELLERPLAN_OPTIONS=../../dev/options.json python -m scripts.fetch_cookidoo_steps --dry-run

# Kellerinventar einspielen (JSON mit fotos/ daneben oder ZIP aus dem Export, mehrfach ausführbar)
TELLERPLAN_OPTIONS=../../dev/options.json python -m scripts.import_inventory ../../lager/data/inventar.json

# Prüfen
ruff check . && ruff format --check .
pytest

# Migration anlegen
alembic revision --autogenerate -m "<beschreibung>"

# BLS-CSV neu erzeugen (im Repo-Root, Excel liegt in dev/bls/)
pip install -r tools/requirements.txt
python tools/bls_convert.py dev/bls/BLS_4_0_2025_DE/BLS_4_0_Daten_2025_DE.xlsx tellerplan/app/data/bls_4_0.csv
```

Tests nutzen eine migrierte Datenbank **ohne** BLS-Daten (`upgrade_to_head(..., skip_data_migrations=True)`); nur `test_database.py` prüft den echten Import.

Lokale Konfiguration und Datenbank liegen in `dev/` (in `.gitignore`); Vorlage ist `dev/options.example.json`.

## Dokumentation

- Projektdoku liegt in `docs/` und wird mit Obsidian gepflegt; Einstieg ist `docs/Start.md`.
- Neue Doku-Notizen immer unter `docs/` anlegen, Wikilinks `[[Notiz]]` sind erlaubt.

## Release

Vor jedem Minor-Release die Liste in `docs/Versionsplan.md#Vor jedem Minor-Release prüfen` durchgehen (z. B. offene Lücke in Pillow).

1. `version` in `tellerplan/config.yaml` erhöhen
2. Tag `vX.Y.Z` pushen (muss zur Version passen, der Workflow prüft das)
3. GitHub Action baut `ghcr.io/<owner>/tellerplan-aarch64:X.Y.Z`, Home Assistant zeigt das Update

## Sicherheit

- Niemals Tokens, `options.json`, Datenbanken oder Exporte committen
- Port 8099: API (`/api/…`) nur mit Token (`Authorization: Bearer …`), Seiten der Vollbild-App nur mit Anmeldung über Home Assistant (OAuth, keine eigenen Passwörter)
- Ingress-Port 8000 ohne eigenes Login; im Add-on nur Anfragen vom Ingress-Proxy `172.30.32.2` und keine API (`/api/…`)

## Ausbaustufen

1. **Kern:** Gerüst, CI/Release, UI-Rahmen (Tab-Leiste), Lebensmittel manuell + Demo-Set, Nährwertrechnung
2. **Rezepte und Plan:** Rezept-Datenmodell, Rezeptliste im Ranking-Look, Rezept anlegen mit Zutaten aus den Lebensmitteln, Nährwerte pro Portion, 1–2-Wochenplan als Tagesliste
3. **Tagebuch:** vier Mahlzeiten, Tageslimit als Halbkreis, Makro-Balken, Übernahme aus dem Plan mit gegessenen Portionen
4. **Importe:** BLS-Import (erledigt), Freitext-Import, Zeilenparser, Matching mit Alias-Lernen, Cookidoo-Sammlung am Rechner, Kurzbefehl an die API
5. **Erweiterungen:** Chefkoch, Einfach Backen, Open-Food-Facts-Barcode, Gewicht per Kurzbefehl

Stufen 1–3 laufen, Stufe 4 teilweise. Ab 0.5.0 gilt der **Versionsplan** in `docs/Versionsplan.md` (0.6.0 Mehrere Benutzer, 0.7.0 Kellerinventar mit Regalen, 0.8.0 Chefkoch und Einfach Backen, 0.9.0 3D-Ansicht des Kellers, 0.10.0 Zugriff von außen, 0.11.0 Apple Health, 0.12.0 REWE-Warenkorb, 0.13.0 Barcode und Vorrat im Regal, 0.14.0 QR-Etiketten). 0.7.0 ist veröffentlicht (2026-12-19). Als Nächstes: **0.8.0**.

## Befunde

Jeder neue Befund (Fehler, Lücke, Risiko aus Review, Pi-Test oder Alltag) kommt in die **nächste noch nicht veröffentlichte Minor-Version** im Versionsplan. Ausnahmen nur per Entscheidung mit Datum: Er gehört fachlich zu einer späteren Version, oder er ist kein echter Befund (dann zu „Ideen und Fragen“ oder mit Begründung schließen). Vor einem Minor-Release wird für jeden offenen Befund der Version entschieden: beheben oder mit Begründung verschieben. Details in `docs/Versionsplan.md#Regel für Befunde`.
