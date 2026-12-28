# Versionsplan

Festgelegt am 2026-11-13 nach Release 0.5.0 (Abgleich mit Cookidoo, siehe [[Cookidoo-Sync]]). Jede Version bekommt vor der Umsetzung eine eigene Planungsnotiz nach dem Muster von [[Cookidoo-Sync]] (Recherche, Entscheidungen, Schritte mit Tests, Test auf dem Pi). Zwischenstände erscheinen als Patch-Versionen der laufenden Version (auf dem Weg zu 0.8.0 also `0.7.x`); die nächste Minor-Version wird erst gesetzt, wenn der Test auf dem Pi vollständig abgeschlossen ist.

Geändert am 2026-11-29: Das Kellerinventar ist als neue **0.7.0** eingeschoben. Alle späteren Versionen rücken um eine Nummer nach (Zugriff von außen ist jetzt 0.8.0 … Barcode 0.12.0). Verweise in früheren Entscheidungen (z. B. K14) sind auf die neuen Nummern umgestellt.

Geändert am 2026-12-19 (Umpriorisierung durch Fabian): Der Import von Chefkoch und Einfach Backen rückt auf **0.8.0** vor, die 3D-Ansicht des Kellers kommt neu als **0.9.0** dazu (bisher „Nicht eingeplant“). Zugriff von außen, Apple Health, REWE-Warenkorb und Barcode rücken dadurch auf 0.10.0 bis 0.13.0. Die QR-Etiketten (bisher Schritt L5 in 0.7.0) werden aus 0.7.0 herausgenommen und kommen als **0.14.0** nach dem Zugriff von außen, damit die Etiketten nur einmal gedruckt werden müssen. Verweise in früheren Entscheidungen sind auf die neuen Nummern umgestellt.

| Version | Ziel | Hängt ab von |
| --- | --- | --- |
| 0.6.0 ✓ | Mehrere Benutzer: Tagebuch und Ziele je HA-Benutzer, dazu alle offenen Befunde (veröffentlicht 2026-11-29) | – |
| 0.7.0 ✓ | Kellerinventar: Kisten und Gegenstände finden und am Handy pflegen (veröffentlicht 2026-12-19) | – (fachlich); Rollen aus 0.6.0 |
| 0.8.0 | Kochschritte von Cookidoo übernehmen, Rezepte von Chefkoch und Einfach Backen importieren, Rezepte und Portionen vor dem Senden an Bring prüfen, ausgewählte Vorratsartikel über 500 g einkaufen | – |
| 0.9.0 | 3D-Ansicht des Kellerabteils (Regale mit ihren Kisten) | 0.7.0 (Regale und Kisten) |
| 0.10.0 | Zugriff von außerhalb des Heimnetzes | 0.6.0 (Benutzer), K28 aus 0.9.0 erledigt |
| 0.11.0 | Verbindung zu Apple Health | 0.6.0 (je Benutzer), 0.10.0 (unterwegs) |
| 0.12.0 | Einkaufstabelle je Woche mit Standardprodukten und Packungen, REWE-Warenkorb automatisch füllen | – (fachlich), Machbarkeit offen |
| 0.13.0 | Lebensmittel per Barcode importieren (Open Food Facts), Vorrat im Regal an die Einkaufsliste anbinden | HTTPS für die Kamera (Ingress, ggf. 0.10.0) |
| 0.14.0 | QR-Etiketten für Kisten und Regale drucken und scannen | 0.7.0 (Keller), 0.10.0 (feste Adresse auch unterwegs) |

## Regel für Befunde

Festgelegt am 2026-11-13:

1. **Jeder neue Befund kommt in die nächste Version** (die nächste Minor-Version, die noch nicht veröffentlicht ist) und steht dort unter „Befunde“.
2. **Ausnahmen gibt es nur per Entscheidung, mit Datum:**
   - Der Befund gehört fachlich zu einer späteren Version im Plan. Dann steht er dort, mit Verweis auf die Entscheidung (Beispiel: K14 HTTPS → 0.8.0).
   - Der Befund ist kein echter Befund (bewusste Entscheidung, Idee, Frage). Dann wandert er nach „Ideen und Fragen“ oder wird mit Begründung geschlossen.
3. Ein Befund, der bis zum Release seiner Version nicht behoben ist, verschiebt sich nicht still: Vor dem Release wird entschieden, ob er die Version blockiert oder mit Begründung in die nächste wandert.

Befunde sind Fehler, Lücken und Risiken aus Reviews, Tests auf dem Pi und dem Alltag. Die Kennungen (`K…` Konzept, `C-…` Code) bleiben, neue Befunde zählen weiter (K16, C-J …).

## Vor jedem Minor-Release prüfen

Festgelegt am 2026-12-26. Diese Punkte bleiben stehen, bis sie erledigt sind, und werden vor jedem Abschluss einer Minor-Version neu geprüft (auch vor 0.8.0). Ergebnis mit Datum hier eintragen.

- [ ] **Pillow (B2, GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940):** Gibt es eine korrigierte Version? Dann `pillow` in `requirements.txt` und `constraints.txt` anheben, die Ausnahme `--ignore-vuln` in `.github/workflows/ci.yml` entfernen und die Fotos im Keller testen (hochladen, drehen, verkleinern). Gibt es keine: Nutzt die App `ImageMath` weiterhin nicht (`grep -rn ImageMath tellerplan/app`), und hat sich die Meldung geändert (andere betroffene Funktionen)? Dann **muss** neu entschieden werden.
  - 2026-12-26: Keine korrigierte Version, 13.0.0 ist die neueste. `ImageMath` wird nicht genutzt. Fabian nimmt die Lücke vorerst in Kauf.

## 0.6.0 – Mehrere Benutzer

**Veröffentlicht am 2026-11-29.** Ausgearbeitet in [[Version-0.6.0]] (2026-11-13): zuerst die Befunde, dann Benutzer und Rollen. Nutzung auch mit HA-Benutzern ohne Admin-Rechte.

**Ziel:** Mehrere Personen im Haushalt nutzen Tellerplan über ihren eigenen Home-Assistant-Benutzer. „Heute“ (Tagebuch) und die Ziele (kcal-Limit, Eiweiß, Fett, KH) gelten je Benutzer; Lebensmittel, Rezepte, Plan und Einkaufsliste bleiben gemeinsam.

**Ansatz** (aus [[Architektur#Wünsche vom 2026-10-28]], vor der Umsetzung zu prüfen):

- Benutzer erkennen: Über Ingress setzt Home Assistant die Kopfzeilen `X-Remote-User-Id`, `X-Remote-User-Name` und `X-Remote-User-Display-Name`. Die Vollbild-App kennt den Benutzer aus der OAuth-Anmeldung (`ha_auth.py`). Ingress-Kopfzeilen nur vom Proxy `172.30.32.2` glauben (wie heute in `security.py`).
- `diary_entry.user_id` (Migration; bestehende Einträge gehören dem ersten Benutzer, der sich nach dem Update anmeldet, oder einem in den Optionen benannten).
- Tabelle `goal` je Benutzer, historisiert mit „gültig ab“: Alte Tage laufen gegen das damalige Ziel (löst K7 zum Teil).
- Regel 6 anpassen: Die Optionen liefern nur noch die Vorgabewerte für neue Benutzer; die eigenen Ziele stehen in der Datenbank und werden auf der Einstellseite gepflegt.

**Offene Fragen**

- Gilt ein Benutzer ohne eigene Ziele mit den Vorgabewerten aus den Optionen, oder muss er sie beim ersten Besuch festlegen?
- ~~Wem gehört ein Eintrag über die API?~~ Verschoben nach 0.9.0 (2026-11-13): Die API liest in 0.6.0 nur.
- Soll man fremde Tage sehen können (z. B. Haushalt gesamt) oder streng getrennt?
- Gehören „Rezept von gestern“, Vorfilter je Mahlzeit und „aus dem Plan übernehmen“ zum Benutzer? (vermutlich ja, sie lesen das Tagebuch)

**Befunde** (alle offenen aus [[Architektur#Ausbaustufen und offene Punkte]], Stand 2026-11-13; dort bleiben sie beschrieben)

| Befund | Kurz | Bezug zu 0.6.0 |
| --- | --- | --- |
| K4 | HA-Sicherung kopiert die laufende SQLite-Datenbank | Datensicherheit; vor der Migration für Benutzer erledigen |
| K6 | Planeintrag gilt nach der ersten gegessenen Portion als erledigt, keine Reste | Entschieden 2026-11-13: kein Befund, Komfort-Idee; 2026-11-29 nach „Nicht eingeplant“ verschoben |
| K7 | Datenmodell-Doku weicht ab (`goal`, `weight`, `import_job`, `shopping` fehlt in der Übersicht) | `goal` wird jetzt gebaut; Rest der Doku nachziehen, `ingredient_alias` gibt es inzwischen |
| K8 | Zwei Schreiber für die Optionen (HA und Einstellseite) | Entfällt weitgehend, wenn Ziele in die Datenbank wandern |
| K9 | Zutat ohne Einheit zählt als Gramm | Prüfen, ob der Zeilenparser das inzwischen abdeckt; sonst beheben |
| K10 | Einkaufsliste trennt „EL“/„el“, „g“/„kg“, „Stück“/„Stk.“ | – |
| K11 | Plan zeigt heute + 14, Einkaufsliste rechnet heute + 13 | – |
| K13 | CSS und JS ohne Version im Link, iPhone behält alte Dateien | Zuletzt bei 0.4.16 aufgefallen |
| K15 | Tagebuch-Snapshot nur mit vier Nährwerten | Snapshot wird für `user_id` ohnehin angefasst |
| C-A | Senden an Bring blockiert bei hängendem Supervisor | – |
| C-C | Optionen und Wertebereiche doppelt in `settings.py` und `config.yaml` | Optionen ändern sich mit den Vorgabezielen |
| C-D | `options.json` nicht atomar geschrieben | wie bei der Token-Datei in 0.4.15 |
| C-E | `modules/shopping` importiert `supervisor` direkt | – |
| C-G | Testlücken: Datumsgrenzen in den Seiten, Coverage, echte Supervisor-Antworten | – |
| C-I | Kleinigkeiten (0 Portionen, `ShoppingItem.optional`, `options.py` vs. `/settings`) | – |
| C-H | Kein CSRF-Schutz für POST-Formulare | Mit mehreren Benutzern und Rollen wichtiger |
| K16 | Vollbild-App: Jeder HA-Benutzer darf nach der Anmeldung alles, auch Optionen und Cookidoo-Zugang (neu, 2026-11-13) | Wird mit den Rollen behoben |
| K27 | App-Symbol fehlt, wenn die Vollbild-App aus Firefox auf den Home-Bildschirm gelegt wird (neu, 2026-11-29) | Behoben 0.5.17, am iPhone bestätigt (2026-11-29) |
| K28 | Entzug der Admin-Rolle nicht auf dem Pi getestet (neu, 2026-11-29) | Blockiert 0.6.0 nicht, als Risiko nach 0.7.0 (Entscheidung 2026-11-29) |
| – | Braucht die Einstellseite `hassio_api`? | Beim Umbau der Einstellseite klären |

Fachlich in eine spätere Version gelegt (Entscheidung 2026-11-13, Regel 2): **K14** (Port 8099 nur HTTP) → 0.10.0, weil es erst mit Zugriff von außen ins Gewicht fällt und dort ohnehin gelöst werden muss.

## 0.7.0 – Kellerinventar ✓

Veröffentlicht am 2026-12-19. K28 nach 0.9.0 verschoben (Entscheidung 2026-12-19).

Ausgearbeitet in [[Version-0.7.0]] (2026-11-29). Grundlage ist das Starterpaket unter `lager/` (Anforderungen und Datenmodell jetzt in [[Kellerinventar]], Prototyp als Claude-Artifact, Datenstand vom 2026-11-29).

**Ziel:** Im Tellerplan gibt es einen Bereich „Keller“: Er zeigt, in welcher Kiste (und welcher Unterbox) ein Gegenstand liegt, findet ihn schnell über eine Suche und zeigt jede Kiste unter einer festen Adresse. Gegenstände lassen sich am Handy samt Foto erfassen. Der Bestand aus dem Prototyp wird einmal übernommen. Die QR-Etiketten sind nicht mehr Teil von 0.7.0, sie kommen mit 0.14.0 (Entscheidung 2026-12-19).

**Rahmen:**

- Eigenes Modul `modules/inventory` mit eigenen Tabellen in derselben Datenbank (Regel 7). Als vierter Tab „Keller“ (entschieden 2026-11-29).
- Kisten-IDs (`k01` …) sind stabil, weil sie auf gedruckten Etiketten stehen.
- Fotos als Dateien unter `/data` (von der HA-Sicherung erfasst), nicht in der Datenbank.
- Regale (entschieden 2026-11-29): Ein Regal hat mehrere Kisten, eine Kiste wird später einem Regal zugeordnet. Gegenstände, vor allem Lebensmittel als Vorrat, können auch direkt im Regal stehen. Der Bestand zählt Packungen, ohne MHD. Die Anbindung an Lebensmittel, Einkaufsliste und Bring kommt erst mit 0.13.0.
- Der Datenbestand (`lager/data/`) ist privat und kommt nicht ins öffentliche Repo.

**Befunde:** siehe [[Version-0.7.0#Befunde]]. Neue Befunde nach dem Release von 0.7.0 kommen nach 0.8.0 (Regel 1).

**Offene Fragen:** siehe [[Version-0.7.0#Offene Fragen]].

## 0.8.0 – Kochschritte von Cookidoo, Rezepte von Chefkoch und Einfach Backen

Von 0.11.0 vorgezogen (Entscheidung 2026-12-19). Ausgearbeitet in [[Version-0.8.0]] (2026-12-20). Neu dazu (Entscheidung 2026-12-20): Jeder Import bringt die Kochschritte mit, setzt sie aber nur, wenn das Rezept noch keine hat (beim Kochen überarbeitete Schritte bleiben). Die vorhandenen Cookidoo-Rezepte ohne Schritte füllt einmal ein Hilfsskript, das per Bash in der HA-Instanz läuft (kein Knopf). Regel 2 wird dafür erweitert. Dazu kommt das Umrechnen von Kuchen auf die Standard-Springform (28 cm).

Neu dazu (Entscheidung 2026-12-26): eine Prüfung von Hand, bevor die Einkaufsliste an Bring geht. Sie zeigt die geplanten Rezepte mit ihren Portionen; Portionen lassen sich ändern und Rezepte auslassen, erst die Bestätigung sendet. Schritt E1 in [[Version-0.8.0]], geplant als 0.7.12. Dazu kommen Vorratsartikel, die in den Einstellungen dafür ausgewählt sind (z. B. Mehl oder Zucker), auf die Einkaufsliste, wenn der Wochenplan mehr als 500 g davon braucht (Entscheidung 2026-12-26, Schritt E2, geplant als 0.7.13). In Bring steht künftig nur die benötigte Menge, nicht mehr das Standardprodukt mit Packungsgröße (Entscheidung 2026-12-26, Schritt E3).

**Befunde:** Neue Befunde nach dem Release von 0.7.0 kommen hierher (Regel 1). Die Code-Untersuchung vom 2026-12-26 ist einsortiert (B9 bis B22). Vor 0.8.0 kommen Q1 (falsche Nährwerte, umgesetzt), Q2 (Zugriff über Ingress, umgesetzt), Q4 (Speichern über Ingress, B23, umgesetzt), Q5 (Speichern über Ingress ohne HTTPS, B25, umgesetzt), I1 (Regale in der Übersicht einklappen, B24, umgesetzt) und Q3 (Fotos), siehe [[Version-0.8.0#Befunde]].

**ToDo vor dem Abschluss:** Pi-Tests zu 0.7.14 und 0.7.15 durchführen, siehe [[Version-0.8.0#ToDo Pi-Test 0.7.15 (Q2)]] und die Punkte 13 und 14 in [[Version-0.8.0#Test auf dem Pi]].

**Ziel:** Rezepte von chefkoch.de und einfachbacken.de lassen sich über ihren Link importieren, so wie Cookidoo-Rezepte: Titel, Standardportionen, Link, Quell-ID und rohe Zutatenzeilen, danach Zuordnen wie gewohnt.

**Rahmen:**

- Regel 2 gilt: Nährwertangaben der Seiten nur als Vergleichswert (`recipe_reference`), nie in der Rechnung.
- Ein Importer je Quelle unter `modules/importers` (wie `cookidoo_page.py`), reine Logik von Seite zu Entwurf; der Abruf der Seite liegt außerhalb des Fachmoduls (wie `cookidoo.py`), gedrosselt, mit Größen- und Zeitgrenze, nur über den geprüften Link der jeweiligen Seite.
- Zeilenparser und gelernte Zuordnungen bleiben gleich; Unterschiede im Zeilenformat der Seiten im Parser abfangen, nicht im Importer.

**Zuerst prüfen** (offener Punkt aus [[Architektur#Ausbaustufen und offene Punkte]]): Liefern beide Seiten strukturierte Daten (JSON-LD `schema.org/Recipe` mit `recipeIngredient` und `recipeYield`)? Wie sehen Links und IDs aus? Was sagen die Nutzungsbedingungen zum Abruf einzelner Rezepte für den eigenen Gebrauch?

**Offene Fragen:** Eingabe zunächst durch Einfügen des Links (in den Einstellungen oder bei den Rezepten); das Teilen-Menü über einen Kurzbefehl ist erst mit 0.10.0 (Zugriff von außen) wirklich nützlich. Kategorie übernehmen oder wie bei Cookidoo selbst wählen?

## 0.9.0 – 3D-Ansicht des Kellerabteils

Neu eingeplant (Entscheidung 2026-12-19), bisher unter „Nicht eingeplant“. Grundlage ist das Konzeptbild in [[Kellerinventar#Konzept 3D-Regal]].

**Ziel:** Im Tab „Keller“ gibt es eine räumliche Ansicht des Kellerabteils: die Regale mit ihren Feldern und Böden, darauf die Kisten. Antippen einer Kiste öffnet ihre Ansicht; ein Suchtreffer lässt sich im Regal hervorheben („wo steht die Kiste?“).

**Rahmen:**

- Teil von `modules/inventory` (Regel 7), keine Abhängigkeit zu anderen Modulen.
- Kein Frontend-Build: Darstellung mit Vanilla JS. Ob dafür CSS-3D bzw. SVG (isometrisch) reicht oder eine Bibliothek als einzelne Datei unter `static/vendor` nötig ist (z. B. three.js), wird zuerst geprüft. Muss am iPhone flüssig laufen.
- Heute weiß eine Kiste nur ihr Regal. Für die Ansicht braucht es den Platz im Regal (Feld, Boden, Position) und den Aufbau des Regals (Anzahl Felder und Böden): neue Spalten an `storage_shelf` und `storage_box` per Alembic-Migration; Kisten ohne Platz erscheinen in einer Ablage neben dem Regal.
- Pflegen des Platzes in der Kistenansicht (wer Kisten bearbeiten darf, siehe Rollen in [[Version-0.7.0#Entscheidungen]]).

**Offene Fragen:** Wie genau soll es sein: schematisch (Kästen in Fächern) oder mit Maßen der Regale und Kisten? Drehen und Zoomen oder feste Blickwinkel? Mehrere Regale im Raum anordnen (Grundriss des Abteils) oder je Regal einzeln? Animation beim Hervorheben eines Treffers?

**Befunde:**

- **B2** Pillow mit bekannter Lücke in `ImageMath` (aus 0.8.0 verschoben, Entscheidung 2026-12-26, siehe [[Version-0.8.0#Befunde]]): Eine korrigierte Version gibt es noch nicht, die App nutzt die Funktion nicht. Blockiert 0.8.0 nicht. Prüfung siehe [[#Vor jedem Minor-Release prüfen]].
- **K28** Entzug der Admin-Rolle live auf dem Pi testen (aus 0.7.0 verschoben, Entscheidung 2026-12-19, siehe [[Version-0.7.0#Befunde]]): Wird jemandem in Home Assistant die Admin-Rolle entzogen, ist die Einstellseite spätestens nach 30 Minuten zu. Im Heimnetz geringes Risiko, darum hier; **muss erledigt sein, bevor die Arbeit an 0.10.0 (Zugriff von außen) beginnt.**
- Aus der Code-Untersuchung, aus 0.8.0 verschoben (Entscheidung 2026-12-26, siehe [[Version-0.8.0#Entscheidungen]], Punkt 19):
  - **B18** (M-1) Hängt Home Assistant, wartet jede Anfrage bis zu 10 s, bei der Benutzerliste nacheinander, weil der Lock während der Abfrage gehalten wird. Nach einem Fehler kurz warten, bevor neu gefragt wird.
  - **B19** (M-5) Home Assistant nimmt Optionen an, mit denen Tellerplan nicht startet (z. B. leere `meal_names`). Eine verständliche Meldung im Protokoll oder ein Start mit Vorgaben fehlt.
  - **B20** (M-13) Die Lebensmittelsuche sortiert nur die ersten 1000 Treffer. Bei den BLS-Zutaten betrifft das nur Suchen mit ein oder zwei Buchstaben.
  - **B21** Niedrige Punkte aus dem Bericht (z. B. Zutat mit Menge 0 im Rezept, OAuth-Code im Zugriffsprotokoll, defekte Cookidoo-Token-Datei, Einträge außerhalb des Planzeitraums). Nur in Stichproben nachgeprüft: vor dem Beheben einzeln prüfen.

## 0.10.0 – Zugriff von außerhalb

**Ziel:** Tellerplan ist unterwegs nutzbar, auf dem iPhone als Vollbild-App und für Kurzbefehle, ohne Abstriche bei der Sicherheit.

**Zu entscheiden:** der Weg nach außen.

| Weg | Vorteile | Nachteile |
| --- | --- | --- |
| Nabu Casa (Home Assistant Cloud) | Ingress samt HTTPS ohne eigenen Aufwand | Kostet; nur Ingress, nicht Port 8099 |
| VPN (Tailscale-Add-on oder Router) | Nichts offen im Internet; alles wie zu Hause | App auf jedem Gerät, VPN muss laufen (auch für Kurzbefehle) |
| Reverse Proxy mit eigener Domain und Zertifikat | Direkt erreichbar, auch für Kurzbefehle | Offen im Internet: Härtung nötig (Anmeldung, Begrenzung von Versuchen, Updates) |

**Befunde:** K14 (HTTPS für Port 8099). **B22** (M-2, aus 0.8.0 zugeordnet, Entscheidung 2026-12-26): Verwaiste Sitzungen werden nie aufgeräumt, und der Refresh-Token von Home Assistant steht im Klartext in der Datenbank. Ein in Home Assistant entzogener Zugang endet schon heute nach spätestens 30 Minuten, sofern Home Assistant erreichbar ist.

**Voraussetzung:** K28 (Entzug der Admin-Rolle, aus 0.9.0) ist auf dem Pi getestet, bevor die Arbeit an 0.10.0 beginnt (Entscheidung 2026-12-19).

**Offene Fragen:** Welcher Weg? Reicht die Anmeldung über Home Assistant für die Vollbild-App von außen? Wie lange gelten Sitzungen unterwegs? Welche feste Adresse bekommen die QR-Etiketten aus 0.14.0?

**HTTPS als Grundlage (Gespräch 2026-12-28, siehe [[Sicherheit-Ingress]]):**

- Verschlüsselung: Von außen laufen Anmeldung, Sitzungs-Cookie, API-Token und Tagebuch über fremde Netze. Ohne VPN ist HTTPS Pflicht.
- Sichere Cookies: Tellerplan setzt `Secure` nur, wenn es selbst HTTPS sieht (`request.url.scheme`). Hinter einem Reverse Proxy prüfen, ob `X-Forwarded-Proto` ankommt und ausgewertet wird, sonst fehlt `Secure`.
- Restlücke aus B25: Über HTTPS schickt der Browser `Sec-Fetch-Site`, die zuerst zählt. Ein anderer Dienst auf demselben Pi (anderer Port) kommt dann als `same-site` und wird abgelehnt; die Ausnahme für `Origin: null` greift nicht mehr. Ein eigenes CSRF-Token wäre dann unnötig.
- iPhone: Manche Browserfunktionen gibt es nur auf sicheren Seiten (z. B. Kamera für 0.13.0, Web-App wie eine echte App).
- HTTPS ist keine Härtung: Bei einer Portfreigabe bleiben Anmeldung für alles, Begrenzung von Anmeldeversuchen, aufgeräumte Sitzungen (B22) und Updates nötig.
- VPN (Tailscale): Der Tunnel verschlüsselt schon, auch bei HTTP. Der Browser sieht aber weiter HTTP, also ohne `Secure`, `Sec-Fetch-Site` und Funktionen sicherer Seiten. Prüfen, ob Tailscale eigene HTTPS-Zertifikate für seine Namen anbietet, dann gäbe es beides.
- Erster Schritt, auch ohne Zugriff von außen: HTTPS im Heimnetz über DuckDNS-Add-on und Let's Encrypt (Name zeigt auf die lokale Adresse, keine Portfreigabe). In der Fritzbox braucht der Name eine Ausnahme beim DNS-Rebind-Schutz. Ob das Zertifikat ohne Portfreigabe geht (Prüfung über DNS), vorher in der Anleitung des Add-ons nachlesen.
- Nabu Casa liefert HTTPS nur für Ingress, nicht für Port 8099 (Vollbild-App, API für Kurzbefehle).

## 0.11.0 – Apple Health

**Ziel:** Gewicht aus Apple Health in Tellerplan, gegessene Nährwerte aus Tellerplan in Apple Health.

**Rahmen:** Apple Health hat keine Schnittstelle für Server; Daten verlassen das iPhone nur über Apps oder Kurzbefehle. Weg darum über Kurzbefehle und die API auf Port 8099 (siehe Stufe 5 „Gewicht per Kurzbefehl“ in [[Architektur]]):

- Gewicht: Kurzbefehl liest das letzte Gewicht aus Health und schickt es an die API (Tabelle `weight`, schon im Datenmodell vorgesehen).
- Nährwerte: Kurzbefehl holt die Tageswerte aus dem Tagebuch und schreibt sie als „Nahrungsenergie“, Eiweiß usw. nach Health. Doppelte Einträge bei mehrfachem Lauf vermeiden.
- Automatisch über eine Automation in der Kurzbefehle-App (z. B. abends), je Benutzer mit eigenem Token: Die API bekommt hier Tokens je Benutzer (Tabelle, nur als Hash gespeichert, in den Einstellungen erzeugen und widerrufen), weil sie erstmals ins Tagebuch schreibt (aus 0.6.0 verschoben, 2026-11-13).

**Offene Fragen:** Wohin zeigt das Gewicht in Tellerplan (Verlauf, Einfluss auf Ziele)? Welche Nährwerte gehen nach Health?

## 0.12.0 – REWE-Warenkorb

**Ziel:** Aus der Einkaufsliste (ohne Vorrat) entsteht ein REWE-Warenkorb mit den Standardprodukten der Grundzutaten, zur Abholung.

**Grundlage:** `food.rewe_id` (0.4.14), Standardprodukte an Grundzutaten, Einkaufsliste (`modules/shopping`), Werkzeuge `tools/rewe_fetch.py` und `tools/rewe_har_extract.py`.

**Einkaufstabelle je Woche** (Wunsch von Fabian, 2026-12-26): Erster Schritt dieser Version und auch ohne REWE-Warenkorb nützlich. Für eine Woche des Plans entsteht eine Tabelle:

| Zutat | Benötigt (g) | Standardprodukt | Packungsgröße | Packungen |
| --- | --- | --- | --- | --- |
| Tomatenmark | 300 | ja! Tomatenmark | 200 g | 2 |

- Die ersten vier Spalten sind gewünscht, „Packungen“ ist das Ziel der Tabelle: benötigte Menge geteilt durch Packungsgröße, aufgerundet.
- Vorhanden: das Standardprodukt an der Grundzutat (`base_ingredient.default_food`), die Packungsgröße als Text (`food.package`) und, wo sie sich lesen lässt, als Einheit „Packung“ mit Grammzahl am Lebensmittel; die Grammzahl je Zutat (`effective_grams`).
- Lücken sichtbar machen statt raten: kein Standardprodukt, BLS-Lebensmittel als Standard (hat keine Packung), Packungsgröße fehlt, Grammzahl unbekannt. Von der Zeile führt ein Link zur Pflege.
- Bring bleibt davon unberührt, dort steht nur die benötigte Menge (0.8.0, E3).
- Offen: Welche Woche gilt (Montag bis Sonntag oder die nächsten 7 Tage)? Zählen schon gesendete Rezepte mit? Seite, Datei (CSV) oder beides? Reste aus angebrochenen Packungen und Vorrat (0.13.0) berücksichtigen?

**Zuerst Machbarkeit klären** (wie Schritt 1 bei [[Cookidoo-Sync]]): REWE hat keine öffentliche Schnittstelle für den Warenkorb. **Achtung:** REWE lehnt automatisierte Abrufe ab (403), und es ist festgelegt, diese Sperre nicht zu umgehen ([[Architektur]], Abschnitt REWE-Produkte). Ein automatischer Warenkorb muss also einen erlaubten Weg finden, sonst bleibt nur der Rückfall. Zu prüfen: inoffizielle Schnittstelle der REWE-App oder -Seite (Anmeldung, Captcha, Nutzungsbedingungen), Mengen umrechnen (Gramm → Packungen), nicht verfügbare Artikel. Rückfall, falls das nicht tragfähig ist: Liste mit Links zu den Produktseiten zum schnellen Abarbeiten.

## 0.13.0 – Lebensmittel per Barcode und Vorrat im Regal

**Ziel:** Ein Markenprodukt lässt sich per Barcode als Lebensmittel anlegen: Kamera auf dem iPhone oder Nummer eintippen, Nährwerte pro 100 g von Open Food Facts, danach wie jedes Lebensmittel nutzbar (Grundzutat, Eintragen, Zuordnen).

**Rahmen:**

- Nur einzelne Produkte auf Abruf, nicht die ganze Datenbank (Vorschlag vom 2026-10-25: mehrere Millionen Produkte, schwankende Qualität, ODbL). `food.source = off`, Barcode als Quell-ID und im eindeutigen Feld `food.barcode` (Migration 0012 „Barcode und Packung“): Ein Produkt, das es schon gibt (z. B. aus dem REWE-Import), wird erkannt und nicht doppelt angelegt.
- Nährwerte landen an `food` (Regel 1); vor dem Speichern anzeigen und bearbeitbar machen, weil die Daten von Open Food Facts lückenhaft sein können. Quelle und Lizenz (ODbL) nennen.
- Kamera im Browser braucht HTTPS: über Ingress gegeben, unterwegs über den Weg aus 0.10.0. Erkennen mit der Barcode-API des Browsers, wo verfügbar, sonst eingetippte Nummer.

**Offene Fragen:** Unterstützt Safari auf dem iPhone die Barcode-Erkennung im Browser, oder braucht es eine kleine Bibliothek (ohne Frontend-Build, also als einzelne Datei unter `static/vendor`)? Produkt auch direkt beim Eintragen auf „Heute“ scannen? Was, wenn Open Food Facts das Produkt nicht kennt (manuell anlegen mit Barcode)?

**Dazu: Vorrat im Regal anbinden** (aus 0.7.0 hierher gelegt, Entscheidung 2026-11-29, siehe [[Version-0.7.0#Entscheidungen]]):

- Ein Gegenstand im Regal zeigt auf ein Lebensmittel (`food`). Der Bestand zählt Packungen, ohne MHD.
- Die Einkaufsliste berücksichtigt den Vorrat im Regal, damit nichts gekauft wird, was schon da ist. Abhängigkeitsrichtung `foods` ← `inventory` ← `shopping` (Regel 7 ergänzen).
- Zu entscheiden: Ergänzt oder ersetzt der Bestand im Regal die heutige Option für Vorratsartikel? Wie werden Packungen gegen die Mengen der Einkaufsliste (Gramm, Stück) gerechnet (Packungsgröße an `food`, Migration 0012)? Wird der Bestand beim Kochen bzw. Eintragen weniger oder nur von Hand gepflegt?
- Passt zum Barcode: Ein gescanntes Produkt lässt sich direkt ins Regal stellen.

## 0.14.0 – QR-Etiketten für Kisten und Regale

Aus 0.7.0 herausgenommen (bisher Schritt L5 in [[Version-0.7.0]], Entscheidung 2026-12-19). Liegt nach 0.10.0, damit die Etiketten gleich die Adresse bekommen, die auch unterwegs funktioniert, und nur einmal gedruckt werden müssen. Bis dahin öffnet man Kisten über Übersicht und Suche; die alten Etiketten zeigen weiter auf das Claude-Artifact.

**Ziel:** Jede Kiste und jedes Regal hat ein QR-Etikett. Scannen mit dem iPhone öffnet direkt die Kisten- bzw. Regalansicht.

**Schritte** (übernommen aus L5):

- [ ] Option für die feste Adresse der Etiketten (z. B. `inventory_public_url`). Die Ingress-Adresse taugt nicht, sie enthält ein wechselndes Token. Die Adresse ergibt sich aus dem Weg nach außen (0.10.0).
- [ ] **Zuerst entscheiden: Wie wird gedruckt?** Normaler Drucker mit Etikettenbogen (z. B. A4 2×5 wie im Prototyp, siehe [[Kellerinventar#Etikett aus dem Prototyp]]) oder Thermodrucker mit selbstklebenden Etiketten von der Rolle. Davon hängen Format, Größe und Druckweg ab. Das Etikett deshalb unabhängig vom Drucker bauen (QR-Code, Kürzel, Name als ein Baustein), das Format aus den Optionen.
- [ ] Druckseite im Browser für das gewählte Format, für einzelne Lagerorte und alle zusammen. Ein Thermodrucker braucht ggf. eine Seite je Etikett mit fester Größe. Ob er aus dem Browser druckt oder einen eigenen Weg braucht (Treiber, App), mit dem gewählten Gerät prüfen.
- [ ] QR-Code ohne Frontend-Build: kleine Bibliothek als einzelne Datei unter `static/vendor` oder serverseitig erzeugt (zu prüfen).
- [ ] Tests: Adresse im Etikett, Bogen bzw. Etiketten für alle Kisten und Regale.
- [ ] Test auf dem Pi: Etikett drucken, mit dem iPhone scannen, die Kiste öffnet sich (im Heimnetz und unterwegs).

**Rahmen:** Drucken dürfen nur Verwalter (Rollen in [[Version-0.7.0#Entscheidungen]]). Kisten- und Regal-IDs sind schon heute stabil, die Ansichten unter `/keller/kiste/<id>` und `/keller/regal/<id>` gibt es seit 0.6.2.

**Offene Fragen:** Welcher Drucker, welche Etikettengröße? Eigene Etiketten für Unterboxen (z. B. K04-A)?

## Nicht eingeplant

Aus [[Architektur#Ausbaustufen und offene Punkte]], ohne Version bis zur nächsten Planung:

- Stufe 4, Rest: Freitext-Import; Kurzbefehl „Teilen“ aus der Cookidoo-App an die API (sinnvoll ab 0.10.0)
- Cookidoo: Anmeldung über den Browser (wartet auf eine neue Version von `cookidoo-api`), Einkaufsliste an Cookidoo statt Bring
- Ideen und Fragen: Planeinträge als gegessen markieren bzw. Reste über Portionen (Meal-Prep, früher K6, verschoben 2026-11-29), einzelne Zutaten vor dem Senden an Bring abhaken (Rest der Idee „Kontrollseite“; die Prüfung von Rezepten und Portionen kommt mit 0.8.0), Einkaufshistorie aus REWE-Bestellungen, Konfigset für Grundzutaten, Synonyme AT/CH, Zusätze im Zeilenparser, Zuordnen-Seite nach Nutzen sortieren
