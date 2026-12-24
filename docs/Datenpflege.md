# Datenpflege

Wie Rezepte und Lebensmittel in die Datenbank kommen und wie man sie später erweitert. Alles läuft am Rechner; der Pi nimmt nur fertige Dateien an (Einstellungen → „Importieren“). Hintergrund und Regeln stehen in [[Architektur]], Einrichten und Release in [[Entwicklung]].

## Überblick

| Was | Quelle | Werkzeug | Ergebnis (in `dev/`) |
| --- | --- | --- | --- |
| Rezepte | Cookidoo-Sammlung (JSON aus dem Ranking-Widget) | `tools/cookidoo_fetch.py` | `cookidoo/…_entwuerfe.json` (Format `tellerplan-recipes`) |
| Rezepte | Chefkoch-Kochbuch (Sammlung im eigenen Browser) | Skript in der Browser-Konsole, siehe [[#Rezepte aus einem Chefkoch-Kochbuch]] | Liste mit einer Rezept-ID je Zeile, z. B. `chefkoch/<kochbuch>.txt` |
| Rezepte | Eigene: Kochbuch, Zettel, Foto, PDF | von Hand oder mit einer KI, siehe [[#Eigene Rezepte als Datei]] | z. B. `rezepte/<name>.json` (Format `tellerplan-recipes`) |
| Markenprodukte | REWE-Favoriten und -Produktseiten aus dem Browser, Open Food Facts | `tools/rewe_har_extract.py`, `tools/rewe_fetch.py` | `Rewe/rewe_lebensmittel.json` (Format `tellerplan-foods`) |
| Eigene Lebensmittel, z. B. Backwaren vom Bäcker | Herstellerseite, fddb, fatsecret (von Hand zusammengetragen) | – | z. B. `brothaus_foods.json` (Format `tellerplan-foods`) |
| Grundzutaten wie Apfel, Zwiebel, Mehl | BLS 4.0 | bereits in der Datenbank (Migration 0005, seit 0.7.8 durch 0023 auf Zutaten reduziert; Gerichte, Gegartes und Fertigprodukte fehlen dort bewusst) | – |

Der Ordner `dev/` ist nicht im Git. Zwischenspeicher (`cookidoo/pages/`, `Rewe/pages/`, `Rewe/off/`) bleiben liegen, damit ein erneuter Lauf nichts doppelt abruft.

## Rezepte aus Cookidoo

1. Sammlung als JSON nach `dev/cookidoo/` legen (Felder `ID`, `Titel`, `Kategorie`, `Portionen`, `URL` …).
2. Entwürfe erzeugen – lädt die öffentlichen Rezeptseiten gedrosselt und nimmt nur die Zutatenzeilen:
   ```bash
   python tools/cookidoo_fetch.py dev/cookidoo/<sammlung>.json dev/cookidoo/<sammlung>_entwuerfe.json
   ```
3. In Tellerplan hochladen (siehe unten). Nährwerte aus Cookidoo werden nur als Vergleich gespeichert, nie gerechnet.

## Rezepte aus einem Chefkoch-Kochbuch

Tellerplan kann Kochbücher nicht selbst lesen, weil Chefkoch sie nur angemeldet ausliefert (Entscheidung 14 in [[Version-0.8.0]]). Der Import unter **Einstellungen → Importieren → „Rezepte von Chefkoch“** nimmt stattdessen eine Liste mit einem Link oder einer ID je Zeile. Diese Liste holst du am schnellsten mit der Konsole der Entwicklertools aus dem Kochbuch.

1. Bei Chefkoch anmelden und das Kochbuch öffnen (`https://www.chefkoch.de/mein-kochbuch/sammlungen/<Nr>`).
2. Ganz nach unten scrollen, bis alle Rezepte geladen sind. Die Seite lädt beim Scrollen nach.
3. F12 → „Konsole“. Edge und Chrome verlangen beim ersten Einfügen einmal die Eingabe `allow pasting`.
4. Das Skript einfügen und mit Enter ausführen:
   ```js
   const ids = [...new Set(
     [...document.querySelectorAll('a[href*="/rezepte/"]')]
       .map(a => a.href.match(/\/rezepte\/(\d+)\//)?.[1])
       .filter(Boolean)
   )];
   console.log(ids.length + ' Rezepte');
   copy(ids.join('\n'));
   ```
5. Die Zahl in der Konsole mit der Zahl der Rezepte im Kochbuch vergleichen. Ist sie kleiner, weiter scrollen und das Skript noch einmal ausführen. Hat das Kochbuch mehrere Seiten, das Skript je Seite ausführen und die Listen zusammenfügen.
6. Die Liste liegt jetzt in der Zwischenablage. Am besten als `dev/chefkoch/<kochbuch>.txt` sichern und dann in das Feld beim Import einfügen. Je Durchgang holt Tellerplan höchstens 20 Rezepte. Der Rest steht danach wieder im Feld, ein weiteres „Importieren“ holt die nächsten.

So arbeitet das Skript:

- `querySelectorAll('a[href*="/rezepte/"]')` sucht alle Links der Seite, deren Ziel `/rezepte/` enthält. `[...]` macht daraus ein Array.
- `match(/\/rezepte\/(\d+)\//)` sucht das Muster `/rezepte/<Ziffern>/`. Die Klammer merkt sich die Ziffern, `?.[1]` gibt genau diese ID zurück. Passt ein Link nicht (z. B. `/rezepte/kategorien/`), kommt `undefined` heraus statt eines Fehlers.
- `filter(Boolean)` wirft die Links ohne ID weg.
- `new Set(...)` entfernt doppelte IDs. Jede Karte verlinkt dasselbe Rezept mehrmals (Bild, Titel).
- `copy(...)` legt die IDs mit einem Zeilenumbruch dazwischen in die Zwischenablage. Die Funktion gibt es nur in der Konsole der Entwicklertools.

Das Skript liest nur, was der Browser schon geladen hat. Es schickt nichts an Chefkoch und verändert die Seite nicht.

**Varianten**

- Ganze Links statt IDs (der Import nimmt beides): `.map(a => a.href.split('?')[0].split('#')[0])` und als Filter `.filter(h => /\/rezepte\/\d+\//.test(h))`.
- Tabelle mit ID, Titel und Link zum Einfügen in Excel:
  ```js
  const rows = [...new Map(
    [...document.querySelectorAll('a[href*="/rezepte/"]')]
      .filter(a => /\/rezepte\/\d+\//.test(a.href))
      .map(a => {
        const url = a.href.split('?')[0];
        const id = url.match(/\/rezepte\/(\d+)\//)[1];
        const title = (a.innerText || a.title || '').trim().split('\n')[0];
        return [id, `${id}\t${title}\t${url}`];
      })
  ).values()];
  copy('id\ttitel\turl\n' + rows.join('\n'));
  ```
  Bleibt ein Titel leer, hing er an einem anderen Link derselben Karte. ID und Link stimmen trotzdem.
- Automatisch nach unten scrollen, bevor man sammelt:
  ```js
  for (let i = 0; i < 30; i++) { window.scrollTo(0, document.body.scrollHeight); await new Promise(r => setTimeout(r, 800)); }
  ```
- Liste als Datei herunterladen statt über die Zwischenablage (nach dem Skript oben):
  ```js
  const blob = new Blob([ids.join('\n')], {type: 'text/plain'});
  Object.assign(document.createElement('a'), {href: URL.createObjectURL(blob), download: 'chefkoch_kochbuch.txt'}).click();
  ```

## Eigene Rezepte als Datei

Rezepte aus unabhängigen Quellen (Kochbuch, Zettel, Foto, PDF) kommen im selben JSON-Format wie die Cookidoo-Sammlung: `tellerplan-recipes`, Version 1. Vorlage: `docs/beispiele/eigene_rezepte.json`. Ein Test importiert diese Datei, sie passt also immer zum Import.

Am Kopf der Datei stehen `format` (`"tellerplan-recipes"`), `version` (`1`), `source` und die Liste `recipes`. Mit `"source": "manual"` erscheinen die Rezepte in der Rezeptliste unter „Eigene“. Ein anderer Name, z. B. `"Omas Kochbuch"`, bekommt einen eigenen Filter-Chip.

| Feld je Rezept | Pflicht | Inhalt |
| --- | --- | --- |
| `source_id` | ja | Eindeutige, dauerhafte Kennung als Text, z. B. `"omas-linsensuppe"`. Daran erkennt ein erneuter Import das Rezept |
| `title` | ja | Titel |
| `servings` | empfohlen | Portionen als Zahl, für die die Mengen gelten; fehlt sie, gilt 1 |
| `ingredients` | empfohlen | Liste, eine Zutat je Zeile: Menge, Einheit, Name (`"250 g Tellerlinsen"`, `"2 Karotten"`, `"Salz"`) |
| `instructions` | nein | Liste, ein Kochschritt je Zeile; `"## Teig"` beginnt einen Abschnitt |
| `category` | nein | Eine Kategorie aus `recipe_categories`, z. B. `"Hauptgericht"` |
| `springform_cm` | nein | Durchmesser der Springform als ganze Zahl |
| `total_time`, `note` | nein | Text; beides landet in der Notiz. Hier auch die Herkunft nennen (Buch, Seite) |
| `source_url` | nein | Link zur Quelle |
| `reference` | nein | Nährwerte pro Portion laut Quelle, nur zum Vergleich: `kcal_per_serving`, `protein_g_per_serving`, `fat_g_per_serving`, `carbs_g_per_serving` |

Nährwerte rechnet Tellerplan immer selbst aus den zugeordneten Lebensmitteln. Unbekannte Felder ignoriert der Import.

**Ablauf:** Datei erzeugen, mit der Quelle vergleichen (vor allem Mengen und Portionen), unter Einstellungen → „Importieren“ hochladen, danach die offenen Zutaten zuordnen. Ein erneuter Import ändert Titel, Portionen, Link, Notiz und Vergleichswerte. Zutaten und vorhandene Kochschritte bleiben; Fehler darin nach dem ersten Import am Rezept beheben.

**Vorlage für eine KI**, zusammen mit Foto oder Text und der Beispieldatei:

```text
Übertrage die Rezepte aus der Quelle in JSON, genau im Format der Beispieldatei
(format "tellerplan-recipes", version 1, source "manual"). Gib nur das JSON aus.
- source_id: kurzer Name aus Kleinbuchstaben, Ziffern und Bindestrichen, je Rezept eindeutig.
- ingredients: eine Zutat je Zeile, Menge und Einheit wie in der Quelle, nichts umrechnen.
- instructions: ein Schritt je Zeile, Abschnitte als "## Titel".
- category: Frühstück, Vorspeise, Hauptgericht, Beilage, Salat, Snack, Dessert, Getränk
  oder Grundrezept.
- note: Herkunft (Buch, Seite). Unleserliches dort nennen.
- Nichts erfinden: Was in der Quelle fehlt, weglassen. Keine Nährwerte schätzen.
```

**Warum JSON und nicht TOML (2026-12-24):** Der Import, die Cookidoo-Sammlung und die Lebensmitteldateien nutzen schon JSON, und Skripte wie KI-Werkzeuge erzeugen es zuverlässig. TOML wäre von Hand etwas angenehmer zu schreiben, wäre aber ein zweites Format für denselben Inhalt.

## Platzhalter aus „Meine Woche“ füllen

Der Abgleich mit Cookidoo lädt Rezepte, die Tellerplan nicht kennt, gleich von ihrer Rezeptseite. Klappt das nicht, bleiben sie Platzhalter (Titel, ID, Link, 1 Portion, keine Zutaten). Am einfachsten: **Einstellungen → Importieren → „Platzhalter füllen“** (braucht die Cookidoo-Verbindung, zeigt je Rezept den Grund, falls es nicht klappt).

Ohne Verbindung geht es weiterhin über den Rechner:

1. Platzhalter in der Rezeptliste am Kennzeichen „Platzhalter“ finden; die ID steht im Link „In Cookidoo öffnen“ (`…/r821223`).
2. Kleine Sammlung `dev/cookidoo/platzhalter.json` anlegen – mehr Felder braucht `cookidoo_fetch.py` nicht, Portionen holt es von der Rezeptseite. Der Titel ersetzt den des Platzhalters:
   ```json
   [
     {"ID": "r821223", "Titel": "Linsen-Dal", "URL": "https://cookidoo.de/recipes/recipe/de-DE/r821223"}
   ]
   ```
3. `python tools/cookidoo_fetch.py dev/cookidoo/platzhalter.json dev/cookidoo/platzhalter_entwuerfe.json`
4. Einstellungen → Importieren → `platzhalter_entwuerfe.json`. Erwartet: „0 neu, N aktualisiert“ und „N Platzhalter … mit Zutaten gefüllt“. Planeinträge, die noch auf 1 Portion standen, bekommen dabei die neuen Standardportionen; von Hand geänderte Portionen bleiben.
5. Rezepte → Zuordnen für die neuen Zutatennamen.

Schon ins Tagebuch eingetragene Platzhalter bleiben bei 0 kcal (Regel 4: vergangene Einträge ändern sich nicht). Soll der Wert stimmen: Eintrag löschen und neu eintragen.

## Markenprodukte aus REWE

REWE lehnt automatisierte Abrufe ab (403); diese Sperre wird nicht umgangen. Die Seiten kommen daher aus dem eigenen Browser.

**Mitschnitt aufnehmen**

1. In Firefox ein **privates Fenster** öffnen (Strg+Umschalt+P), **nicht** bei REWE anmelden – die Produktseiten sind öffentlich. So landen weder Konto-Cookies noch Bestellungen oder Telefonnummer im Mitschnitt.
2. Die Linkliste `dev/Rewe/rewe_lebensmittel_offen.html` in diesem Fenster öffnen.
3. F12 → „Netzwerkanalyse“, im Zahnrad-Menü **„Logs beibehalten“** einschalten (sonst löscht Firefox das Protokoll bei jedem Seitenwechsel). Optional Filter „HTML“, um die Datei klein zu halten.
4. Links nacheinander im selben Tab öffnen, mit Alt+← zurück. Am meisten bringen Produkte, die als Standard hinter einer Grundzutat stehen sollen (Milch, Joghurt, Käse …); Drogerie und loses Obst überspringen.
5. Rechtsklick in die Anfrageliste → „Alle als HAR speichern“, Datei nach `dev/Rewe/`.

Alternativ Edge/Chrome: neuere Versionen exportieren HAR-Dateien standardmäßig bereinigt, ohne `Cookie`-, `Set-Cookie`- und `Authorization`-Header.

**Auswerten**

```bash
python tools/rewe_har_extract.py          # neueste .har in dev/Rewe/
python tools/rewe_fetch.py dev/Rewe/rewe_json/rewe_favoriten.json dev/Rewe/rewe_lebensmittel.json
```

- `rewe_har_extract.py` liest nur eine feste Feldliste: Favoriten (einmal), Bestellpositionen (Titel, EAN, Menge, Kategorie) und Produktseiten (nach `dev/Rewe/pages/`). Preise, Kennungen, Telefonnummer, Kommentare und Adressen werden verworfen; ein Selbsttest bricht ab, falls doch etwas davon in einer Ausgabe landet. Auch gekürzte, ungültige HAR-Dateien gehen.
- `rewe_fetch.py` nimmt Nährwerte aus den gespeicherten Produktseiten, sonst über den Barcode aus Open Food Facts (gedrosselt, Pause bei „zu viele Anfragen“). Was noch fehlt, steht wieder in der Linkliste.
- **Danach die HAR-Datei löschen.** Sie enthält Cookies, bei angemeldeter Sitzung auch Bestelldaten.

Die Favoriten (`rewe_favoriten.json`) stammen aus einem Mitschnitt mit Anmeldung, weil REWE sie nur angemeldet ausliefert. Neue Favoriten erfordern also einmal einen angemeldeten Mitschnitt – danach die Datei sofort löschen.

## Eigene Lebensmittel als Datei

Mehrere eigene Lebensmittel auf einmal (z. B. das Sortiment eines Bäckers) kommen als Datei im Format `tellerplan-foods`, Quelle `custom`. Nährwerte gelten je 100 g; `units` ist optional und bringt z. B. das Stückgewicht mit, das dann beim Eintragen als „Stück (80 g)“ zur Auswahl steht.

```json
{
  "format": "tellerplan-foods",
  "version": 1,
  "foods": [
    {
      "source": "custom",
      "source_id": "brothaus:handgedrehte",
      "name": "BrotHaus Handgedrehte (Dinkelbrötchen)",
      "brand": "BrotHaus",
      "kcal": 250, "protein_g": 8.0, "fat_g": 1.5, "carbs_g": 49.0,
      "fiber_g": null, "sugar_g": null, "salt_g": null,
      "units": [{ "name": "Stück", "grams": 80 }]
    }
  ]
}
```

- Pflicht: `source`, `source_id` (eindeutig, z. B. `bäcker:produkt`), `name`, `kcal`, `protein_g`, `fat_g`, `carbs_g`
- Optional: `brand`, `barcode`, `package`, `fiber_g`, `sugar_g`, `salt_g`, `units`, `rewe_id` (Produktnummer im REWE-Shop; fehlt sie, wird sie aus `url` gelesen, wenn das ein Link auf eine REWE-Produktseite ist)
- Weitere Felder (z. B. `source_url`, `note`) stören nicht, werden aber nicht gespeichert.
- Ein erneuter Import erkennt die Lebensmittel an `source_id` und aktualisiert sie; von Hand angepasste Einheiten bleiben.

## In Home Assistant übernehmen

1. Läuft auf dem Pi eine ältere Version, zuerst aktualisieren (Apps → Tellerplan → Aktualisieren). Migrationen laufen beim Start; vorher sichert das Add-on die Datenbank (`app.db.<Zeitstempel>.bak`, die letzten drei bleiben).
2. In Tellerplan Einstellungen → **Importieren**, am besten am Rechner (über die HA-Seitenleiste oder `http://<IP>:8099/`):
   1. zuerst **Lebensmittel**: `dev/Rewe/rewe_lebensmittel.json`
   2. dann **Rezepte**: `dev/cookidoo/<sammlung>_entwuerfe.json`

   Die Datei sagt selbst, was sie enthält. Ein erneuter Import legt nichts doppelt an: Lebensmittel werden am Barcode erkannt und aktualisiert (Kurzname und eigene Einheiten bleiben), Rezepte an Quelle und ID (Zutaten und Zuordnungen bleiben).
3. **Zuordnen** (Rezepte → „Zuordnen“), von oben nach unten:
   - Gewürze, Salz, Wasser: Haken „ohne Nährwerte“
   - Grundzutaten mit eigenen Produkten als Standard, z. B. „Milch“ → Berchtesgadener Bio-Milch
   - übrige mit BLS-Produkten, zuletzt „Ohne Produkt“ und „Einheiten“

## Später erweitern

- **Weitere REWE-Produkte:** neuen Mitschnitt nach obigem Muster, beide Skripte ausführen, `rewe_lebensmittel.json` erneut hochladen. Vorhandene Produkte werden aktualisiert, neue kommen hinzu.
- **Weitere Rezepte:** neue Sammlung oder ergänzte Sammlung durch `cookidoo_fetch.py`, Entwürfe hochladen; bekannte Zutatennamen bringen ihre Grundzutat gleich mit.
- **Eigenes Produkt von Hand:** Lebensmittel → „+ Neu“ mit Hersteller und Nährwerten von der Packung.

## Stand 2026-10-26

- 172 Cookidoo-Rezepte mit 2.529 Zutatenzeilen als Entwürfe
- 185 REWE-Favoriten; 80 davon mit Nährwerten (57 aus Produktseiten, 23 aus Open Food Facts), 104 noch in der Linkliste
- Offen: Einkaufshistorie aus REWE-Bestellungen (siehe [[Architektur#Ausbaustufen und offene Punkte]])
