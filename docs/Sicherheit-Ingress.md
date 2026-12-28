# Sicherheit über Ingress – Befunde B23 und B25 (2026-12-28)

Zusammenfassung der Fehlersuche und Gespräche vom 2026-12-28: warum Speichern über die Seitenleiste von Home Assistant nicht mehr ging, was die Ursache war, wie wir es gelöst haben und welches Restrisiko wir bewusst tragen. Die Schritte stehen in [[Version-0.8.0#Q4: Speichern über Ingress (0.7.16)]] und [[Version-0.8.0#Q5: Speichern über Ingress ohne HTTPS (0.7.17)]], die Regeln in [[Architektur]].

## Kurzfassung

- **Symptom:** Seit 0.7.15 lehnte Tellerplan über die Seitenleiste jedes normale Formular mit „Anfrage von einer fremden Seite abgelehnt“ ab (403), z. B. Löschen auf „Heute“ und das Einspielen des Kellerinventars. Auf Port 8099 ging alles.
- **Ursache:** Über Ingress schickt der Browser bei Formularen `Origin: null` (B23). Die Behebung in 0.7.16 setzte auf `Sec-Fetch-Site`, die der Browser aber nur an HTTPS-Adressen schickt; Home Assistant läuft hier über `http://192.168.178.71:8123` (B25).
- **Entscheidung (2026-12-28):** `Origin: null` ist erlaubt, wenn die Anfrage nachweislich über den Ingress-Proxy kommt. Umgesetzt in 0.7.17.
- **Restrisiko:** Ein anderer Dienst auf demselben Pi könnte über den Browser ein Formular einschmuggeln. Klein, dokumentiert, vorerst kein eigenes CSRF-Token.

## Wie es dazu kam

1. **CSRF-Schutz (Befund C-H):** `SameOriginMiddleware` in `security.py` lehnt schreibende Anfragen (POST, PUT, PATCH, DELETE) ab, die nicht von der eigenen Seite kommen. Sonst könnte eine fremde Webseite in deinem Browser ein Formular an Tellerplan schicken, und der Browser hängte die Anmeldung an.
2. **B15 (0.7.15, Schritt Q2):** Die Prüfung wirkte über Ingress nicht, weil der Ingress-Pfad mit `/api/` beginnt und die JSON-API ausgenommen war. Seit 0.7.15 prüft Tellerplan auch über Ingress. Zur selben Zeit wurde die JSON-API über Ingress gesperrt (B16); mit dem Fehler hat das nichts zu tun.
3. **B23 (0.7.16, Schritt Q4):** Home Assistant setzt auf jede Antwort `Referrer-Policy: no-referrer`. Der Browser schickt bei Formularen dann `Origin: null` und keinen `Referer`. Die Prüfung erkannte die eigene Seite nicht und lehnte ab. Behoben über `Sec-Fetch-Site`.
4. **B25 (0.7.17, Schritt Q5):** Der Pi-Test mit 0.7.16 schlug fehl, im Protokoll stand „von null, erwartet 192.168.178.71:8123“. `Sec-Fetch-Site` war nicht angekommen: Browser schicken die Kopfzeile nur an sichere Adressen (HTTPS, `localhost`). Die Tests hatten sie von Hand gesetzt.

**Lehre:** Annahmen über Kopfzeilen des Browsers nicht nur im Quellcode nachsehen und im Test von Hand setzen, sondern einmal echt prüfen (Entwicklertools, Reiter „Netzwerk“, Request Headers), und zwar über die Adresse, die wir wirklich nutzen.

## Der Weg einer Anfrage über Ingress

```
Browser
  │  POST http://192.168.178.71:8123/api/hassio_ingress/<token>/diary/entries/131/delete
  │  Cookie ingress_session, Origin: null, kein Referer, kein Sec-Fetch-Site (HTTP)
  ▼
Home Assistant Core (Port 8123)       prüft Anmeldung und Ingress-Sitzung
  ▼
Supervisor = Ingress-Proxy (172.30.32.2, internes Netz auf dem Pi)
  │  POST /diary/entries/131/delete          ← Pfad ohne Präfix
  │  X-Ingress-Path: /api/hassio_ingress/<token>
  │  X-Remote-User-Id / -Name: angemeldeter HA-Benutzer
  │  X-Forwarded-Host: 192.168.178.71:8123
  ▼
Tellerplan, Ingress-Port 8000 (nur im internen Netz, nicht im Heimnetz)
```

- **URL:** Der vordere Teil (`/api/hassio_ingress/<token>`) ist die Adresse, unter der Home Assistant das Add-on einblendet. Der hintere Teil (`/diary/entries/131/delete`) ist der eigentliche Befehl an Tellerplan.
- **`ingress_session`** ist ein Cookie von Home Assistant, keine URL. Home Assistant prüft es; Tellerplan liest es nie.
- **Kopfzeilen vom Proxy:** `X-Ingress-Path` nennt den Präfix. Tellerplan setzt ihn als `root_path`, damit alle Links und Formular-Adressen stimmen. `X-Remote-User-*` sagt, wer angemeldet ist (Tagebuch und Ziele je Benutzer). `X-Forwarded-Host` ist der Host, den der Browser aufgerufen hat; gegen ihn prüfen wir einen echten `Origin`.
- **172.30.32.2** ist nicht die Adresse des Pi im Heimnetz (die ist 192.168.178.71), sondern die des Supervisors im internen Docker-Netz von Home Assistant OS. Jede Ingress-Anfrage kommt bei uns von dort an.

## Die Lösung in 0.7.17

Eine Kopfzeile allein beweist nichts, denn jeder, der den Port erreicht, kann sie setzen. Darum gilt eine Anfrage nur als „über Ingress“, wenn alles zusammen stimmt (`_from_ingress_proxy` in `security.py`):

| Bedingung | Warum |
|---|---|
| Ingress-Port (8000) | Port 8099 ist die Vollbild-App und kommt nie über Ingress |
| Absender `172.30.32.2` | Nur der Ingress-Proxy hat diese Adresse; im Add-on lehnt Tellerplan andere Absender am Ingress-Port ohnehin ab |
| `X-Ingress-Path` gesetzt | Der Proxy hat die Anfrage als Ingress weitergereicht |

`PortAccessMiddleware` prüft das und vermerkt es an der Anfrage. `SameOriginMiddleware` lässt `Origin: null` nur mit diesem Vermerk durch. Unverändert bleibt:

- `Sec-Fetch-Site` zählt zuerst, falls vorhanden (HTTPS).
- Eine fremde Seite mit echtem `Origin` wird abgelehnt, über Ingress und auf Port 8099.
- `Origin: null` auf Port 8099 oder von einer anderen Adresse wird abgelehnt und protokolliert.
- Die JSON-API gibt es über Ingress nicht (B16).

Warum das reicht: Was über den Proxy kommt, hat Home Assistant schon geprüft. Eine fremde Webseite bekommt das Cookie `ingress_session` nicht mitgeschickt, weil Home Assistant es mit `SameSite=Strict` setzt (im Quellcode nachgesehen, siehe B15).

## Restrisiko (bewusst akzeptiert)

- **Was offen bleibt:** Cookies unterscheiden nicht nach Port. Eine Webseite auf demselben Pi, aber unter einem anderen Port (z. B. die Oberfläche eines anderen Add-ons), gilt für das Cookie von Home Assistant als dieselbe Site. Öffnest du sie im Browser, könnte sie ein Formular mit `Origin: null` an die Ingress-Adresse schicken.
- **Was dafür nötig wäre:** ein bösartiges oder gehacktes Add-on mit Weboberfläche auf dem Pi, das nur ein Admin installieren kann. Dazu müsste der Angreifer die Ingress-Adresse mit dem Token kennen. Die Fritzbox hilft hier nicht, denn die Anfrage käme aus dem eigenen Browser, also von innen.
- **Bewertung:** klein, aber nicht null. Wer schon eigenen Code auf dem Pi laufen hat, kommt meist auch anders an die Daten.
- **Was es schließen würde:** ein eigenes CSRF-Token in jedem Formular und jeder HTMX-Anfrage, unabhängig von Browser und HTTP. Das ist ein größerer Umbau aller Templates; vorerst nicht geplant. Ebenfalls gelöst wäre es mit HTTPS für Home Assistant, dann zählt wieder `Sec-Fetch-Site`.

## Cookies in Tellerplan

Tellerplan setzt drei eigene Cookies, alle `HttpOnly` und `SameSite=Lax`, bei HTTPS auch `Secure`:

| Cookie | Wofür | Lebensdauer |
|---|---|---|
| `tellerplan_login` | Während der Anmeldung (OAuth mit PKCE: `state` und `verifier`), nur für `/login/callback` | 10 Minuten |
| `tellerplan_session` | Sitzung der Vollbild-App auf Port 8099; in der Datenbank steht nur der SHA-256-Hash des Schlüssels | 400 Tage |
| `plan_layout` | Ansicht des Wochenplans | 1 Jahr |

Über Ingress setzt Tellerplan kein Anmelde-Cookie; dort übernimmt Home Assistant mit `ingress_session`. Werte von `tellerplan_session` und `ingress_session` nie weitergeben, damit wäre man angemeldet. In der Datenbank liegt der Refresh-Token von Home Assistant im Klartext, darum auch die Datenbank nicht weitergeben.

## Kann Tellerplan fremden Code ausführen?

Nein, soweit der Code zeigt (gesucht am 2026-12-28): kein `eval`/`exec`, kein `subprocess` oder `os.system`, kein `pickle` oder `yaml.load`, keine Templates aus Benutzertext; Jinja maskiert alle Werte. Importe (Cookidoo, Chefkoch, Einfach Backen, Dateien) liefern nur Daten. Das Kellerinventar-ZIP wird im Speicher gelesen, nicht entpackt.

Restrisiko sind die Bibliotheken, vor allem Pillow beim Lesen hochgeladener Fotos. Darum steht die Prüfung auf offene Lücken in Pillow vor jedem Minor-Release in [[Versionsplan]]. Hochladen dürfen nur angemeldete Benutzer, das ZIP nur Admins.

## Wenn doch Code im Container liefe

Angriffskette: (1) Lücke in einer Bibliothek, z. B. ein präpariertes Foto, hochgeladen von jemandem mit Anmeldung, (2) der Code liest, was im Container liegt, (3) er ruft damit Dienste auf.

- **Was er sieht:** nur `/data` (Datenbank, Fotos, `options.json` mit dem API-Token von Tellerplan) und die Umgebung des Containers, darin `SUPERVISOR_TOKEN`.
- **Was er nicht kann:** Das Add-on hat kein `privileged`, kein Host-Netz, keinen Docker-Zugriff und kein `hassio_api`; andere Add-ons, Backups oder den Supervisor steuert er nicht.
- **Größter Hebel:** `homeassistant_api: true` in `config.yaml`. Damit darf das Add-on die API von Home Assistant aufrufen. Wir brauchen das nur für `todo.add_item` (Bring-Liste), das Recht gilt aber für alle Dienste, etwa Licht oder Automationen. Ein engeres Recht bietet Home Assistant für Add-ons nach unserem Kenntnisstand nicht. Ausweg wäre, Bring direkt anzusprechen und das Recht abzuschalten; das ist nicht geplant (2026-12-28).

## Fehlersuche, wenn wieder abgelehnt wird

- **Browser:** F12 → „Netzwerk“ → Anfrage anklicken → Request Headers: `Origin`, `Referer`, `Sec-Fetch-Site`, Cookie. Unter „Anwendung“ bzw. „Speicher“ → Cookies stehen die Cookies je Adresse.
- **Add-on-Protokoll:** Jede Ablehnung steht dort als „Schreibende Anfrage abgelehnt: … von …, erwartet …“. „von null“ heißt `Origin: null`, „von Sec-Fetch-Site …“ heißt, der Browser hat die Kopfzeile geschickt.
