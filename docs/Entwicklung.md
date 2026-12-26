# Entwicklung

Alles, was man braucht, um Tellerplan lokal zu bauen, zu prüfen und zu veröffentlichen. Hintergrund steht in [[Architektur]].

## Einrichten

```bash
cd tellerplan/app
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
```

Lokale Konfiguration anlegen (der Ordner `dev/` ist nicht im Git):

```bash
cp dev/options.example.json dev/options.json
```

Ein relativer `database_path` gilt relativ zur `options.json`, also landet die Datenbank in `dev/app.db`.

## Starten

```bash
# in tellerplan/app
export TELLERPLAN_OPTIONS=../../dev/options.json   # PowerShell: $env:TELLERPLAN_OPTIONS="../../dev/options.json"
alembic upgrade head
uvicorn main:create_app --factory --reload --host 0.0.0.0 --port 8000
```

Danach `http://localhost:8000` öffnen, am iPhone über die PC-IP im WLAN.

Die BLS-Zutaten (rund 2.760) kommen mit `alembic upgrade head` automatisch in die Datenbank (Migration `0005`, reduziert durch `0023`).

Zum Ausprobieren 8 Demo-Rezepte auf Basis der BLS-Lebensmittel laden; das Skript ergänzt dabei gängige Einheiten (z. B. 1 Stück Ei = 58 g). Mehrfach ausführbar, Rezepte tragen `source_id` mit dem Präfix `demo:`.

```bash
python -m scripts.seed_demo
```

Wie im Add-on, mit Backup, Migration und beiden Ports: `python -m serve`.

## Ports und Zugriff

| Port | Zweck | Zugriff |
| --- | --- | --- |
| 8000 | Ingress (nur Seiten; die API ist im Add-on gesperrt, lokal offen) | ohne Login, nur über Home Assistant erreichbar |
| 8099 | JSON-API für Kurzbefehle und Skripte | nur `/api/…`, nur mit `Authorization: Bearer <api_token>` |

Beide Ports bedient dieselbe App in einem Prozess (`serve.py`); die Regeln stehen in `security.py`.

## Prüfen

```bash
ruff check . && ruff format --check .
pytest
pytest --cov   # mit Bericht zur Abdeckung (fehlende Zeilen je Datei)
```

CI führt beides bei jedem Push und Pull Request aus (`.github/workflows/ci.yml`), die Tests mit `--cov`. Die Abdeckung ist nur ein Bericht ohne Mindestwert (entschieden 2026-11-13); Stand 0.5.4: 91 %.

## Datenbank und Migrationen

- Modelle erben von `db.Base` und liegen im jeweiligen Modul unter `modules/`.
- Jede Schemaänderung ist eine Alembic-Migration:

  ```bash
  alembic revision --autogenerate -m "<beschreibung>"
  ```

- Beim Add-on-Start sichert `serve.py` die Datenbank, wenn eine Migration ansteht (`app.db.<Zeitstempel>.bak`, die letzten drei bleiben), und migriert dann auf den neuesten Stand.

## BLS aktualisieren

1. Neue ZIP-Datei von [blsdb.de](https://blsdb.de/download) nach `dev/bls/` laden und entpacken (nicht im Git).
2. CSV erzeugen (im Repo-Root):

   ```bash
   pip install -r tools/requirements.txt
   python tools/bls_convert.py dev/bls/<ordner>/<Daten>.xlsx tellerplan/app/data/bls_<version>.csv
   ```

3. Datenmigration nach dem Muster von `migrations/versions/…_0005_bls_4_0.py` anlegen, die die neue CSV liest; vorhandene Einträge werden über den BLS-Code aktualisiert, neu angelegt werden nur Einträge mit `kind = ingredient` (sonst kommen die mit `0023` entfernten zurück). Die Spalte `kind` setzt `tools/bls_kinds.py`; neue oder geänderte BLS-Codes dort prüfen.
4. `data/README.md` (Quelle, Version) anpassen.

Lizenz CC BY 4.0: Das Max Rubner-Institut muss als Quelle genannt werden; die App zeigt das auf den Lebensmittel-Seiten.

## Release

1. `version` in `tellerplan/config.yaml` erhöhen.
2. Committen, Tag `vX.Y.Z` setzen und beides zusammen pushen: `git push --atomic origin main vX.Y.Z`. Ohne Tag sieht Home Assistant die neue Version schon, das Image gibt es aber nicht („Check supervisor log“).
3. `.github/workflows/release.yml` prüft Tag gegen Version und baut `ghcr.io/spurzylinder/tellerplan-aarch64:X.Y.Z`.
4. Erst wenn die Action grün ist, in Home Assistant aktualisieren.

**Workflows (Stand 2026-11-02):**

- Das Image baut auf einem nativen arm64-Runner (`ubuntu-24.04-arm`, für öffentliche Repos kostenlos) statt emuliert mit QEMU. Mit der Cookidoo-Bibliothek dauerte der emulierte Bau gut 4 Minuten (vorher 2), nativ 52 Sekunden (0.4.8).
- Kein Build-Cache: Ein Tag-Lauf kann den Cache anderer Tags nicht lesen, er griff also nie und kostete nur das Hochladen. Jedes Image entsteht frisch.
- Alle Actions sind auf Commit-SHAs festgeschrieben, die Version steht als Kommentar dahinter. Ein Tag wie `v4` lässt sich nachträglich auf anderen Code umhängen, eine SHA nicht. Aktualisieren: `git ls-remote https://github.com/<owner>/<action> refs/tags/<version>` und SHA samt Kommentar ersetzen.
- Rechte so knapp wie möglich: CI nur `contents: read`, Release zusätzlich `packages: write`; `checkout` ohne gespeicherte Zugangsdaten (`persist-credentials: false`).
- Alle Laufzeitpakete, auch die indirekten, stehen mit exakter Version in `tellerplan/app/constraints.txt` (ohne Prüfsummen); die CI prüft sie mit `pip-audit` (seit 0.4.15, siehe [[Cookidoo-Sync#Sicherheitsprüfung der Bibliothek]]).

Beim ersten Release muss das Paket in GitHub unter *Packages* auf **public** gestellt werden, damit Home Assistant es ohne Login laden kann.

Warum Repo und Image öffentlich sind und welche privaten Varianten es gäbe, steht in [[Sichtbarkeit]].

### Abhängigkeiten aktualisieren

`requirements.txt` nennt die direkten Pakete, `constraints.txt` legt alle Versionen fest; `requirements.txt` bindet sie per `-c constraints.txt` ein. Für ein Update:

1. Version in `requirements.txt` ändern (bzw. bei einem indirekten Paket nur in `constraints.txt`).
2. In einer frischen Umgebung ohne `constraints.txt` auflösen: `python -m venv /tmp/neu && /tmp/neu/bin/pip install <direkte Pakete aus requirements.txt>`, dann `pip freeze` und die Versionen in `constraints.txt` übernehmen (Kopfkommentar behalten).
3. Lokal installieren, `pytest`, und `pip-audit -r constraints.txt --no-deps --disable-pip`.
4. Bei einem Wechsel von `cookidoo-api` die [[Cookidoo-Sync#Sicherheitsprüfung der Bibliothek]] wiederholen.

## Add-on in Home Assistant einbinden

*Einstellungen → Add-ons → Add-on Store → ⋮ → Repositories* und `https://github.com/SpurZylinder/tellerplan-ha` hinzufügen.
