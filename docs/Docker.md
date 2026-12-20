# Docker – Tellerplan im Container

Wie Tellerplan als Home-Assistant-Add-on im Container läuft, wo was liegt, wie man hineinschaut und wie dieselbe App lokal ohne Container läuft. Stand 2026-12-20, zusammengetragen bei der Planung von [[Version-0.8.0]].

## Grundbegriffe

- **Image:** die unveränderliche Vorlage. Sie wird beim Release von der GitHub Action aus `tellerplan/Dockerfile` gebaut und als `ghcr.io/<owner>/tellerplan-aarch64:X.Y.Z` veröffentlicht.
- **Container:** ein laufender Prozess aus diesem Image. Er hat ein eigenes Dateisystem, eigene Prozesse und ein eigenes Netzwerk, aber **keinen eigenen Kernel**: Er nutzt den von HA OS mit. Ein Container ist keine virtuelle Maschine und startet deshalb in Sekunden.
- **Hauptprozess:** Beim Start des Add-ons erzeugt der Supervisor den Container und startet `/run.sh`. Das ruft `python -m serve` auf (Sicherung, Migration, Webserver auf den Ports 8000 und 8099). Der Container lebt, solange dieser Prozess läuft.
- Home Assistant nennt Add-ons inzwischen **„Apps“**. Die Container heißen darum `app_<hash>_tellerplan` (früher `addon_<hash>_tellerplan`). Der Hash steht für das Add-on-Repository.

Das alles sind Docker-Grundlagen. Tellerplan nutzt nichts Fortgeschrittenes: Das Einbinden von `/data` übernimmt der Supervisor für jedes Add-on.

## Was im Container wo liegt

Das Dateisystem im Container setzt sich aus zwei Quellen zusammen.

### Aus dem Image (alles außer `/data`)

| Ort | Inhalt | Herkunft |
| --- | --- | --- |
| `/app` | die App: `main.py`, `modules/`, `scripts/`, `migrations/`, `web/` … | `COPY app/ .`: Inhalt von `tellerplan/app/` im Stand des Release-Tags |
| `/app/data` | `bls_4_0.csv` und `README.md` | `tellerplan/app/data/` aus dem Repo, **nicht** die Laufzeitdaten |
| `/run.sh` | Startskript | `tellerplan/run.sh` |
| `/usr/local/lib/python3.14/…` | Python mit den Paketen aus `requirements.txt` | `pip install` im Dockerfile |
| `/bin`, `/etc` … | Debian-Grundsystem | Basis-Image `python:3.14-slim-trixie` |

Änderungen in diesem Teil sind beim nächsten Neustart weg; ein Update ersetzt ihn ganz durch das neue Image. Code wird darum nur im Repo geändert und kommt per Release in den Container.

### Vom Host eingebunden: `/data`

Der Supervisor legt auf dem Host einen eigenen Datenordner je Add-on an (auf HA OS etwa unter `/mnt/data/supervisor/addons/data/<slug>/`) und bindet ihn als `/data` in den Container ein (Bind-Mount, wie `docker run -v <host-ordner>:/data`). Er schreibt auch die `options.json` dorthin, mit den Werten aus der Add-on-Konfiguration.

| Datei/Ordner | Inhalt |
| --- | --- |
| `/data/options.json` | Add-on-Optionen |
| `/data/app.db` | die Datenbank: Lebensmittel, Rezepte, Plan, Tagebuch, Ziele, Keller (alles in einer Datei, Regel 7) |
| `/data/cookidoo_token.json` | Tokens des Cookidoo-Zugangs (Rechte 600) |
| `/data/inventory/…` | Fotos aus dem Keller |
| `/data/…backup…` | Sicherungen der Datenbank vor Migrationen (`serve.py`) |

`/data` übersteht Updates und Neustarts und wird von der HA-Sicherung erfasst (`backup: cold`: Home Assistant hält das Add-on dafür kurz an). Weitere Ordner bindet Tellerplan nicht ein, in `config.yaml` steht kein `map:` (möglich wären z. B. `/share` oder die HA-Konfiguration).

Was Tellerplan selbst dazu beiträgt, ist klein und für Add-ons üblich:

| Wo | Was |
| --- | --- |
| `Dockerfile` | `TELLERPLAN_OPTIONS=/data/options.json` |
| `config.yaml` | Vorgabe `database_path: /data/app.db`, `backup: cold` |
| `settings.py` | Token-Datei und Fotos liegen neben der Datenbank (`database_path.with_name(…)`) |
| `serve.py` | Sicherung der Datenbank vor den Migrationen |

## In den Container schauen

### Voraussetzung

- Das Community-Add-on **„Advanced SSH & Web Terminal“** mit ausgeschaltetem **Schutzmodus** (Add-on-Seite, Schalter „Schutzmodus“, danach neu starten). Das offizielle „Terminal & SSH“ hat keinen Zugriff auf Docker.
- Ein Hinweis zur Fehlersuche: `docker ps | grep …` zeigt bei einem Fehler nichts, weil die Fehlermeldung an `grep` vorbeigeht. Darum zuerst `docker ps` allein aufrufen.
- Nach der Arbeit den Schutzmodus wieder einschalten.

### Befehle

```bash
docker ps --format '{{.Names}}' | grep -i teller     # Namen finden, z. B. app_<hash>_tellerplan
docker exec -it app_<hash>_tellerplan bash           # Shell im laufenden Container
docker exec app_<hash>_tellerplan cat /data/options.json   # nur ausgeben, ohne Shell
```

`docker exec` startet **einen zusätzlichen Prozess im schon laufenden Container**, neben dem Webserver. Er sieht dasselbe wie die App: dasselbe Dateisystem (`/app`, `/data`), dieselben Umgebungsvariablen (z. B. `TELLERPLAN_OPTIONS`), dasselbe Netzwerk (`ps aux` zeigt `python -m serve`).

- `exit` beendet nur die eigene Shell, die App läuft weiter.
- Ist das Add-on gestoppt, gibt es keinen Container: „No such container“ bzw. „is not running“.
- `docker run` wäre etwas anderes: Es erzeugt einen **neuen** Container aus dem Image, ohne die Einbindung von `/data`. Das braucht man hier nicht.

### Die Eingabezeile

`root@6c775f68-tellerplan:/app#` heißt:

| Teil | Bedeutung |
| --- | --- |
| `root` | Benutzer root, also Administrator im Container |
| `6c775f68-tellerplan` | Hostname des Containers (vergibt Home Assistant) |
| `/app` | aktuelles Verzeichnis. `docker exec` startet im `WORKDIR` aus dem Dockerfile. Das Home-Verzeichnis von root ist `/root` (`cd ~`) |
| `#` | root (ein normaler Benutzer hätte `$`) |

Achtung bei relativen Pfaden: `cd data` aus `/app` führt nach `/app/data` (BLS-Tabelle aus dem Repo), die Laufzeitdaten liegen in `/data` (`cd /data`).

### Regeln

- **Im Container nur lesen.** Änderungen unter `/app` sind nach dem Neustart weg. Änderungen unter `/data` bleiben, gehen aber an der App vorbei. In die Datenbank nie von Hand schreiben; Schemaänderungen nur per Alembic.
- **Skripte** der App laufen genauso als zusätzlicher Prozess und finden ihre Optionen über `TELLERPLAN_OPTIONS`, z. B. das Hilfsskript aus [[Version-0.8.0]]:

  ```bash
  docker exec -it app_<hash>_tellerplan python -m scripts.fetch_cookidoo_steps --dry-run
  ```

  Sie greifen parallel zur laufenden App auf dieselbe `app.db` zu und sollten darum in kleinen Blöcken schreiben, damit SQLite die App nicht lange sperrt.
- **Den Cookidoo-Token kopieren** (z. B. für einen Test am Rechner) nur mit Vorsicht: Cookidoo tauscht das Refresh-Token bei jeder Erneuerung aus. Erneuert die Kopie, ist die Verbindung auf dem Pi danach ungültig. Eine Kopie also nur benutzen, solange das Access-Token gültig ist, ohne zu erneuern, und danach löschen. Den Token nie committen (`dev/` ist in `.gitignore`).

## Lokal ohne Container

Dieselbe App läuft lokal, gesteuert über zwei Umgebungsvariablen. Einen eigenen Schalter für „lokal“ gibt es nicht.

### Pfade: `TELLERPLAN_OPTIONS`

`settings.options_path()` liest die Variable, ohne sie gilt der Add-on-Standard `/data/options.json`.

- **Im Container** setzt das Dockerfile `TELLERPLAN_OPTIONS=/data/options.json`. Dort steht `database_path: /data/app.db`, ein absoluter Pfad.
- **Lokal** startet man mit `TELLERPLAN_OPTIONS=../../dev/options.json` (siehe [[Entwicklung]]). In `dev/options.json` steht `"database_path": "app.db"`, ein relativer Pfad. `settings.load_settings` löst ihn relativ zum Ordner der Optionsdatei auf, die Datenbank liegt also in `dev/app.db`. Token-Datei, Fotos und Sicherungen liegen neben der Datenbank und damit ebenfalls in `dev/`.

`database_path` ist also eine normale Option: Der Unterschied steckt allein in der Optionsdatei, auf die die Variable zeigt. `dev/` ersetzt lokal den Ordner `/data`.

### Add-on oder lokal: `SUPERVISOR_TOKEN`

Der Supervisor gibt jedem Add-on beim Start `SUPERVISOR_TOKEN` mit; lokal fehlt die Variable. `supervisor.supervisor_token()` liefert das Token oder `None`, und daran entscheidet die App alles, was nur im Add-on Sinn hat:

| Wo | Im Add-on (Token da) | Lokal (kein Token) |
| --- | --- | --- |
| `security._reject_foreign_ingress` | Port 8000 nur vom Ingress-Proxy `172.30.32.2` | jeder, z. B. `localhost` |
| `web/access._identify` | Benutzer aus den Kopfzeilen von Home Assistant, Rolle aus dessen Benutzerliste | fester Benutzer `LOCAL_USER` („Lokal“, Verwalter) |
| `settings.save_options` | Optionen über die Supervisor-API speichern, dann `options.json` | nur `dev/options.json` |
| Einkaufsliste, Einstellungen | Senden an Bring über Home Assistant | ausgeblendet bzw. gesperrt |

In den Tests werden beide Fälle gezielt gesetzt (eigene Optionen mit Wegwerf-Datenbank, mit und ohne `SUPERVISOR_TOKEN`). Eine Netzsperre verhindert, dass ein Test das echte Home Assistant erreicht.

Wer lokal versehentlich `SUPERVISOR_TOKEN` setzt, bekommt das Verhalten des Add-ons, und die Aufrufe an `http://supervisor/…` scheitern. Das stört nur beim Entwickeln und ist kein Sicherheitsrisiko, denn im Add-on kann niemand die Variable entfernen.
