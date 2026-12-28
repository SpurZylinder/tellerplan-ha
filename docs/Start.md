# Tellerplan – Dokumentation

Einstieg in die Projektdoku. Dieser Ordner ist der sichtbare Teil des Obsidian-Vaults.

## Notizen

- [[Architektur]] – Ziele, Module, Datenmodell, Abläufe, Ausbaustufen
- [[Entwicklung]] – lokal einrichten, starten, prüfen, migrieren, veröffentlichen
- [[Docker]] – Tellerplan im Container: was wo liegt (`/app`, `/data`), hineinschauen mit `docker exec`, lokal ohne Container
- [[Datenpflege]] – Rezepte (Cookidoo) und Produkte (REWE, Open Food Facts) aufbereiten und importieren
- [[Version-0.6.0]] – 0.6.0 (veröffentlicht 2026-11-29): Befunde, dann mehrere Benutzer und Rollen
- [[Version-0.7.0]] – 0.7.0 (veröffentlicht 2026-12-19): Kellerinventar (Kisten, Regale, Suche, Pflege mit Fotos)
- [[Version-0.8.0]] – 0.8.0 (Stand 0.7.17, Befunde aus der Code-Untersuchung in Arbeit): Kochschritte von Cookidoo, Chefkoch und Einfach Backen, Springform umrechnen, Prüfung vor Bring
- [[Kellerinventar]] – Anforderungen, Austauschformat, Etikett-Layout und 3D-Konzept fürs Kellerinventar
- [[Versionsplan]] – nächste Versionen 0.8.0 bis 0.14.0 und die Regel für Befunde
- [[Cookidoo-Sync]] – Abgleich mit dem Cookidoo-Kalender (0.5.0): Plan, Regeln, Tests, Sicherheitsprüfung
- [[Cookidoo-API-Architektur]] – Aufbau und Datenströme der Bibliothek `cookidoo-api`
- [[DetailedDesign/README|Detailed Design]] – eine Seite je Quelldatei: Zweck, Funktionen, Aufrufketten
- [[Obsidian]] – wie dieser Vault eingerichtet ist
- [[Sichtbarkeit]] – warum Repo und Image öffentlich sind und wie es privat ginge
- [[Sicherheit-Ingress]] – Speichern über Ingress (B23, B25): Ursache, Entscheidung, Restrisiko, Cookies, Rechte des Add-ons

## Stand

Stand 0.7.0 (2026-12-19): Stufen 1–3 laufen auf dem Raspberry Pi, aus Stufe 4 sind BLS, Cookidoo-Sammlung und Zuordnen fertig, dazu der Abgleich mit Cookidoo. Seit 0.6.0 nutzen mehrere Personen Tellerplan über ihren eigenen Home-Assistant-Benutzer, mit eigenem Tagebuch, eigenen Zielen und Rollen ([[Version-0.6.0]]). Seit 0.7.0 gibt es den Tab „Keller“ mit Regalen, Kisten, Suche und Pflege samt Fotos ([[Version-0.7.0]]). Offen in Stufe 4: Freitext-Import und Kurzbefehl an die API. Bis 0.7.13 (2026-12-26) dazugekommen: Kochschritte von Cookidoo, Import von Chefkoch und Einfach Backen, Springform umrechnen, Prüfung der Rezepte und Portionen vor dem Senden an Bring ([[Version-0.8.0]]). Als Nächstes: Abschluss von 0.8.0, siehe [[Versionsplan]].

- [x] Repo-Gerüst, Home-Assistant-Add-on-Struktur
- [x] FastAPI-App mit zentralen Einstellungen (`settings.py`)
- [x] SQLite + Alembic mit automatischer Migration beim Start
- [x] CI (Ruff + pytest) und Release (arm64-Image nach GHCR)
- [x] UI-Rahmen mit Tab-Leiste (Heute · Plan · Rezepte), Einstellungen über das Zahnrad auf „Heute“
- [x] Lebensmittel anlegen, suchen, Einheiten pflegen; Demo-Set
- [x] Nährwertrechnung (`modules/nutrition`)
- [x] Rezepte: Liste im Ranking-Look, Detail, Anlegen, Zutaten aus den Lebensmitteln
- [x] Kochansicht mit Schritten und mitlaufenden Zutaten; Link „In Cookidoo öffnen“
- [x] Plan: Spalten oder Liste, drei Tage zurück und zwei Wochen voraus, Rezepte verschieben
- [x] Heute als Tages-Dashboard: Halbkreis mit Rest kcal, Makro-Balken, Eintragen pro Mahlzeit, Übernahme aus dem Plan
- [x] BLS 4.0: rund 2.760 Zutaten (von 7.140 Einträgen), Suche mit Ranking und unscharfer Suche, Demo-Rezepte auf BLS-Basis
- [x] Einkaufsliste: zwei Wochen Plan ab heute, ohne Vorratsartikel (ausgewählte ab großer Menge doch), nach Prüfung über die HA-Integration an Bring
- [x] Einstellseite in der App: kcal-Limit und Makro-Ziele, gespeichert in den Add-on-Optionen
- [x] Erstes Release `v0.1.0`
- [x] Live-Betrieb in Home Assistant auf dem Raspberry Pi
- [x] Vollbild-App mit Anmeldung über Home Assistant
- [x] Cookidoo-Sammlung: Abruf am Rechner, Zeilenparser, Import, Zuordnen mit Standardartikeln (Stufe 4)
- [ ] Importe: Freitext, Kurzbefehl an die API (Stufe 4)
- [x] Komfort beim Eintragen (2026-10-28): Standard-Einheiten EL/TL, kcal je Zutat, Kategorie als Auswahl, Vorfilter je Mahlzeit, Rezept von gestern als Vorschlag
- [x] Zuordnen (2026-10-29): Vorschläge statt Neuanlage, toleranter Namensvergleich, Grundzutaten zusammenführen
- [x] Cookidoo-Kalender synchronisieren (0.5.0, [[Cookidoo-Sync]])
- [x] REWE-Produktnummer an Lebensmitteln (0.4.14)
- [x] Heute und Ziele je HA-Benutzer, Rollen Verwalter/Benutzer (0.6.0, [[Version-0.6.0]])
- [x] Kellerinventar: Tab „Keller“, Regale, Kisten, Suche, Pflege mit Fotos, Sichern und Einspielen (0.7.0, [[Version-0.7.0]])
