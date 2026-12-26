# Tellerplan

Kalorien zählen, Rezepte verwalten und die Woche planen – direkt in Home Assistant.

## Zugang

- **Oberfläche in Home Assistant:** über die Seitenleiste (Ingress), ohne eigenes Login.
- **Vollbild-App:** `http://<IP von Home Assistant>:8099/`, z. B. `http://192.168.178.20:8099/`. Die Anmeldung läuft über Home Assistant. Admins von Home Assistant sind in Tellerplan Verwalter, alle anderen Benutzer (siehe „Benutzer und Rollen“). In den Einstellungen von Tellerplan lässt sich das Gerät wieder abmelden; das entzieht den Zugang auch in Home Assistant.
- **API:** ebenfalls Port 8099, aber unter `/api/…` und nur mit `Authorization: Bearer <api_token>`. Ohne gesetzten Token ist die API gesperrt, über Ingress immer.

### Vollbild-App auf dem iPhone

1. Port 8099 im Abschnitt „Netzwerk“ des Add-ons eintragen (Vorgabe 8099).
2. In Safari `http://<IP von Home Assistant>:8099/` öffnen und mit dem Home-Assistant-Benutzer anmelden.
3. Teilen → „Zum Home-Bildschirm“. Tellerplan startet dann im Vollbild mit eigenem Symbol.

Erreicht das iPhone Home Assistant unter einer anderen Adresse als Tellerplan (anderer Host oder Port), diese als `homeassistant_url` eintragen.

**IP-Adresse statt `homeassistant.local`:** Über `homeassistant.local` kann iOS nach der Anmeldung mit `NSURLErrorDomain` scheitern (vermutlich löst iOS den Namen per IPv6 auf, Port 8099 ist aber nur über IPv4 erreichbar). Zuverlässig ist die IP-Adresse, z. B. `http://192.168.178.20:8099/`. Damit das Symbol auf dem Home-Bildschirm dauerhaft funktioniert, dem Raspberry Pi im Router eine feste IPv4-Adresse geben (FRITZ!Box: „Diesem Netzwerkgerät immer die gleiche IPv4-Adresse zuweisen“).

## Optionen

| Option | Bedeutung |
| --- | --- |
| `daily_kcal_limit` | Vorgabe-Tageslimit in kcal (für Benutzer ohne eigene Ziele) |
| `protein_goal_g`, `fat_goal_g`, `carbs_goal_g` | Vorgabe-Makroziele in Gramm pro Tag (für Benutzer ohne eigene Ziele) |
| `meal_names` | Namen der Mahlzeiten im Tagebuch |
| `plan_default_meal` | Vorausgewählte Mahlzeit, wenn ein geplantes Rezept eingetragen wird (muss in `meal_names` stehen) |
| `suggest_yesterday_meals` | Mahlzeiten, bei denen beim Eintragen das Rezept vom Vortag (gleiche Mahlzeit) oben steht und vorausgewählt ist, z. B. `Mittag`, `Snacks` |
| `frequency_window_days` | Beim Eintragen stehen Lebensmittel und Rezepte weiter oben, die du in so vielen zurückliegenden Tagen oft gegessen hast (gleiche Mahlzeit zählt doppelt); Vorgabe 90 |
| `recipe_categories` | Auswahl für die Kategorie eines Rezepts, z. B. Hauptgericht, Beilage, Snack, Vorspeise |
| `hidden_recipe_categories` | Kategorien, die die Rezeptliste unter „Alle“ und „★ Favoriten“ ausblendet; sichtbar über ihren eigenen Chip oder die Suche. Vorgabe `Vorspeise`, leer = nichts ausblenden; nur Werte aus `recipe_categories` gelten |
| `default_springform_cm` | Deine Springform in cm (10–40, Vorgabe 28). Ein Rezept mit einer anderen Form lässt sich auf diese Größe umrechnen, siehe „Springform umrechnen“ |
| `import_min_servings` | Ein neu importiertes Rezept von Chefkoch oder Einfach Backen mit weniger Portionen wird auf so viele hochgerechnet (1–20, Vorgabe 4): Mengen und Portionen wachsen, die Nährwerte pro Portion bleiben. Kuchen mit Springform bleiben, wie die Quelle sie angibt, ebenso Angaben wie „1 Brot“ |
| `meal_categories` | Vorfilter beim Eintragen: je Zeile eine Mahlzeit (`meal`) und eine Kategorie (`category`); mehrere Zeilen je Mahlzeit erlaubt. Mahlzeiten ohne Zeile zeigen alle Rezepte |
| `standard_units` | Gramm je Einheit für alle Lebensmittel ohne eigene Angabe (`unit`, `grams`), Vorgabe 1 EL = 15 g, 1 TL = 5 g, 1 ml = 1 g; eine Einheit am Lebensmittel geht vor (z. B. Öl 1 ml = 0,92 g). Liter rechnen ohne eigene Angabe über ml (1 l = 1000 ml). Bei einer älteren Installation fehlt `ml` noch: einmal mit `grams: 1` von Hand ergänzen |
| `ranking_protein_weight` | Startwert des Reglers Eiweiß/Kalorien in der Rezeptliste (0–1) |
| `pantry_keywords` | Vorrat: Stichwörter für Artikel, die nicht auf die Einkaufsliste kommen; trifft Wörter, die damit enden („salz“ → „Meersalz“) |
| `pantry_buy_keywords` | Stichwörter aus `pantry_keywords`, die bei großer Menge doch auf die Einkaufsliste kommen, z. B. `mehl`; Vorgabe leer. Bequemer unter Einstellungen → „Vorrat für große Mengen auswählen“ |
| `pantry_max_grams` | Grenze dafür in Gramm (1–10000, Vorgabe 500): Erst wenn die Rezepte einer Einkaufsliste zusammen mehr brauchen, wird der Artikel gekauft |
| `bring_list_entity` | To-do-Liste der Bring-Integration für die Einkaufsliste, z. B. `todo.furth`; leer = nicht senden |
| `cookidoo_locale` | Sprache und Land von Cookidoo für den Abgleich mit „Meine Woche“, z. B. `de-DE` (cookidoo.de), `de-AT`, `de-CH`; Vorgabe `de-DE` |
| `homeassistant_url` | Adresse von Home Assistant aus Sicht des iPhones, z. B. `http://homeassistant.local:8123`; leer = gleicher Host wie Tellerplan, Port 8123 |
| `api_token` | Token für Kurzbefehle und Skripte |
| `allowed_users` | Home-Assistant-Benutzernamen, die Tellerplan nutzen dürfen; leer = alle (außer Systemkonten) |
| `inventory_photo_max_px` | Keller: Fotos werden beim Hochladen auf diese Kantenlänge in Pixeln verkleinert (Vorgabe 1600) |
| `database_path` | Pfad der SQLite-Datenbank (Standard `/data/app.db`, Teil der HA-Backups) |

Tageslimit, Makro-Ziele, Bring-Liste und Vorrat lassen sich auch in Tellerplan ändern: auf „Heute“ oben rechts das Zahnrad. Die Werte landen in denselben Optionen und erscheinen auch hier im Reiter „Konfiguration“. Gespeichert werden nur die Felder, die dort geändert wurden; eine Änderung, die vorher hier im Reiter gemacht wurde, bleibt erhalten.

**Benutzer und Rollen:** Tellerplan kennt keine eigenen Passwörter, es nutzt die Benutzer von Home Assistant. Admins sind **Verwalter**: Sie ändern Optionen, verbinden Cookidoo, importieren und löschen Rezepte und Lebensmittel. Alle anderen sind **Benutzer**: Heute, Plan, Rezepte, Lebensmittel, Zuordnen, Einkaufsliste und Abgleich mit Cookidoo. Die Option `allowed_users` (Benutzernamen) beschränkt, wer überhaupt hereinkommt; leer heißt alle. Systemkonten und deaktivierte Benutzer kommen nie herein. Für Familienmitglieder genügen Benutzer ohne Admin-Rechte, am besten mit „Nur im lokalen Netz anmelden“; sie nutzen die Vollbild-App. Das Panel in der Seitenleiste von Home Assistant sehen nur Admins.

**Ziele je Benutzer:** Unter Einstellungen → „Meine Tagesziele“ legt jeder seine eigenen Ziele fest. Sie gelten ab dem Tag der Änderung; vergangene Tage behalten ihre damaligen Ziele. Wer nichts speichert, hat die Vorgabeziele aus den Optionen.

**Tagebuch je Benutzer:** Jeder sieht auf „Heute“ nur, was er selbst eingetragen hat; Plan, Rezepte und Einkaufsliste sind gemeinsam. Einträge aus der Zeit davor gehören noch niemandem: Ein Verwalter ordnet sie unter Einstellungen → „Bisherige Tagebucheinträge“ einmal einem Benutzer zu.

**Einkaufsliste:** „🛒 Einkaufsliste“ im Plan zeigt zuerst zur Prüfung die noch nicht gesendeten Rezepte der nächsten zwei Wochen mit ihren Portionen. Dort lassen sich Portionen ändern (gilt auch im Plan) und Rezepte auslassen; „Mengen neu berechnen“ zeigt die Artikel dazu. Erst „Bestätigen und an Bring senden“ schickt die Zutaten der angehakten Rezepte an die Bring-Liste, ausgelassene bleiben offen. Vorrat wie Mehl kommt nur auf die Liste, wenn er in den Einstellungen dafür angehakt ist und die Rezepte zusammen mehr als die Grenze (500 g) brauchen; die Prüfung zeigt den Vergleich. Rezepte aus Cookidoo, deren Zutaten noch fehlen, werden angezeigt, aber nicht gesendet. Das Senden läuft im Hintergrund, die Seite zeigt den Fortschritt und am Ende das Ergebnis. Artikel heißen wie die Grundzutat („Tomatenmark“), in den Details steht nur die benötigte Menge, kein Produkt. Steht ein Artikel schon mit Angaben offen in Bring, wird er ergänzt („200 g“ + „300 g“ → „500 g“) statt doppelt angelegt; hast du die Angabe in Bring von Hand geändert, wird die neue Menge angehängt. Ein Eintrag ohne Angaben (z. B. von Hand „Oliven“) bleibt, wie er ist; der Artikel aus dem Rezept kommt als eigener Eintrag dazu. Jedes Rezept gilt als gesendet, sobald seine Artikel angekommen sind.

**Springform umrechnen:** Unter „Bearbeiten“ lässt sich an einem Rezept die Springform eintragen, für die seine Mengen gelten (z. B. 26 cm). Die Rezeptseite zeigt dann „Springform 26 cm“ und „Umrechnen“ mit deiner Form aus `default_springform_cm` als Ziel; das Ziel lässt sich vorher ändern. Eine Vorschau nennt den Faktor (über die Fläche, 26 → 28 cm ≈ 1,16) und die neuen Portionen, erst „Umrechnen“ ändert das Rezept. Alle Mengen und die Standardportionen wachsen dauerhaft mit, Zeilen ohne Menge („Salz“) bleiben. Ein Stück bleibt also gleich groß, die Nährwerte pro Portion bleiben gleich; Plan und Tagebuch ändern sich nicht. Die Kochschritte nennen womöglich noch die alte Form, darum steht auf der Kochen-Seite „Umgerechnet auf 28 cm (Quelle: 26 cm), Backzeit prüfen“.

Steht beim Start eine Migration an, sichert das Add-on die Datenbank vorher als `app.db.<Zeitstempel>.bak`; die letzten drei Sicherungen bleiben erhalten. Schlägt die Sicherung fehl (z. B. Speicher voll), startet das Add-on nicht und lässt die Datenbank unverändert; der Grund steht im Protokoll.

**Wiederherstellen:** Startet Tellerplan nach einem Update nicht mehr, unter Einstellungen → System → Backups die letzte Sicherung vor dem Update wählen und daraus nur Tellerplan wiederherstellen. Das bringt Datenbank, Fotos und Optionen zurück; was danach eingetragen wurde, fehlt. Lege darum vor jedem Update eine Sicherung an. Die `.bak`-Dateien liegen im Datenordner des Add-ons und sind nur die Reserve, falls es keine solche Sicherung gibt.

Für eine Sicherung in Home Assistant hält das Add-on kurz an (`backup: cold`), damit die Datenbank vollständig und stimmig gesichert wird. Tellerplan ist dann für ein paar Sekunden nicht erreichbar.

**Keller:** Der Tab „Keller“ zeigt alle Regale und Kisten, eingeklappt; Antippen zeigt den Inhalt, Unterboxen sind eingerückt. Fotos öffnen sich groß über der Seite. **Pflegen:** Antippen eines Namens öffnet den Gegenstand zum Bearbeiten (Ort, „liegt in“, Anzahl, Notiz, Link, wichtig, prüfen, Foto aufnehmen oder wählen). „+ Neu“ in der Übersicht und „+ Gegenstand“ in Kiste oder Regal legen etwas an; „+ Gegenstand hinein“ legt etwas in eine Unterbox. Im Regal ändern − und + den Vorrat um eine Packung; „✓ geprüft“ entfernt das Fragezeichen. Löschen sowie Kisten und Regale anlegen und Kürzel ändern dürfen nur Verwalter; eine Kiste einem Regal zuordnen darf jeder. Die Suche oben findet beim Tippen Gegenstände, Notizen, Kisten und Regale, Groß- und Kleinschreibung und Umlaute spielen keine Rolle („kuhl“ findet „Kühlakkus“); bei Treffern in Unterboxen steht der Weg darüber (Kiste › Unterbox). Die Chips filtern nach Kiste oder zeigen nur, was noch zu prüfen ist (?). Rot = wichtig. Jede Kiste hat eine eigene Adresse, `/keller/kiste/<id>` (z. B. `…/keller/kiste/k01`), die man als Lesezeichen speichern kann; ältere Etiketten mit `#k01` werden dorthin weitergeleitet. QR-Etiketten aus Tellerplan sind geplant.

**Kellerinventar sichern** (Verwalter): Einstellungen → „Kellerinventar sichern“ lädt Regale, Kisten und Gegenstände samt Fotos als ZIP herunter. Dasselbe ZIP (oder eine `inventar.json` aus dem bisherigen Claude-Artifact) lässt sich dort wieder einspielen; im ZIP dürfen `inventar.json` und `fotos/` ganz oben oder gemeinsam in einem Ordner liegen. Einträge werden an ihrer ID erkannt und aktualisiert, nichts wird gelöscht; ist etwas an der Datei falsch, wird nichts geändert und die Seite nennt alle Fehler. Die Fotos liegen in `/data/inventory_photos` und sind Teil der Sicherung von Home Assistant.

## Cookidoo

Einstellungen → Cookidoo → „Verbinden“ meldet Tellerplan bei Cookidoo an (OAuth). E-Mail und Passwort gehen nur einmal an Cookidoo und werden nicht gespeichert; Tellerplan behält nur die Anmeldung (Tokens) in `/data/cookidoo_token.json`, die sich selbst erneuert und Teil der HA-Backups ist. „Trennen“ löscht sie. Das Land richtet sich nach `cookidoo_locale`.

**Abgleich mit „Meine Woche“:** Im Plan oben „⇄ Cookidoo“. Tellerplan zeigt zuerst eine Vorschau für heute bis zum Planende und schreibt erst nach „Übernehmen“. Was in Cookidoo eingeplant ist, landet im Plan, und Cookidoo-Rezepte aus dem Plan landen in „Meine Woche“. Bei Widersprüchen gewinnt Cookidoo; vergangene Tage und Portionen bleiben unberührt. Rezepte, die Tellerplan noch nicht kennt, lädt es nach dem Übernehmen gleich von ihrer Rezeptseite in Cookidoo (Zutatenzeilen und Portionen; Nährwerte der Seite nur zum Vergleich), dazu die Kochschritte über die Anmeldung. Abschnitte wie „Reis“ oder „Sauce“ erscheinen auf der Kochen-Seite als Zwischenüberschrift. Kochschritte, die schon im Rezept stehen, ändert ein Import nie. Klappt das nicht (Seite nicht erreichbar, Titel passt nicht), bleiben sie Platzhalter mit Titel und Link; „Einstellungen → Importieren → Platzhalter füllen“ versucht es erneut und nennt den Grund. Abgeglichen wird nur auf Knopfdruck.

**Kochschritte für vorhandene Rezepte nachholen:** Rezepte, die schon vor 0.7.1 aus Cookidoo kamen, haben keine Kochschritte. Ein Hilfsskript holt sie einmal nach, ohne Knopf in der App. Es braucht den verbundenen Cookidoo-Zugang und ändert nur Rezepte ohne Schritte, und an ihnen nur die Schritte. Vorher eine Sicherung in Home Assistant anlegen. Aufruf über das Add-on „Advanced SSH & Web Terminal“ (Schutzmodus vorübergehend aus):

```bash
docker ps --format '{{.Names}}' | grep -i teller          # Name, z. B. app_<hash>_tellerplan
docker exec -it app_<hash>_tellerplan python -m scripts.fetch_cookidoo_steps --dry-run
docker exec -it app_<hash>_tellerplan python -m scripts.fetch_cookidoo_steps --limit 3
docker exec -it app_<hash>_tellerplan python -m scripts.fetch_cookidoo_steps
```

`--dry-run` listet nur, welche Rezepte betroffen wären. Das Skript fragt ein Rezept je Sekunde ab und meldet am Ende, was gefüllt, übersprungen (z. B. Titel in Tellerplan geändert) oder bei Cookidoo ohne Schritte war. Es lässt sich gefahrlos wiederholen.

Cookidoo bietet keine offizielle Schnittstelle; Tellerplan nutzt die Bibliothek `cookidoo-api`, auf der auch die Cookidoo-Integration von Home Assistant aufbaut. Ändert Vorwerk etwas, kann der Abgleich zeitweise ausfallen; der Plan funktioniert dann weiter wie bisher.

## Rezept aus Link

Rezepte → „Aus Link“ (alle Benutzer): Adresse eines Rezepts von Cookidoo, Chefkoch oder Einfach Backen einfügen. Tellerplan erkennt die Quelle, importiert das Rezept und öffnet es. Ist es schon da, wird es nur geöffnet; ein leerer Platzhalter aus „Meine Woche“ wird gefüllt. Kochschritte von Cookidoo gibt es nur, wenn Cookidoo in den Einstellungen verbunden ist. Mehrere Rezepte auf einmal importieren Verwalter unter Einstellungen → Importieren, siehe die nächsten Abschnitte.

## Chefkoch

Einstellungen → Importieren → „Rezepte von Chefkoch“ (Verwalter): Links oder Rezept-IDs einfügen, je Zeile eines, z. B. alle Rezepte aus deinem Kochbuch bei Chefkoch. Ob der Link den Titel enthält, spielt keine Rolle; `1082671214034473` genügt. Zeilen mit `#` davor sind Notizen. Tellerplan holt Titel, Portionen, Zutatenzeilen, Kochschritte, die Springform und eine Kategorie (Hauptspeise → Hauptgericht, Salat → Salat, Getränk oder Shake → Getränk, Kuchen oder Torte → Dessert; nur Kategorien aus `recipe_categories`). Nährwerte von Chefkoch erscheinen nur zum Vergleich. Schon importierte Rezepte werden nicht noch einmal abgerufen und bleiben, wie sie sind. Je Durchgang holt Tellerplan höchstens 20 Rezepte, eines pro Sekunde; der Rest steht danach wieder im Feld, ein weiteres „Importieren“ holt die nächsten. Chefkoch-Plus-Rezepte werden nicht importiert. Hat ein neues Rezept weniger als `import_min_servings` Portionen (Vorgabe 4), rechnet Tellerplan es beim Anlegen darauf hoch; die Notiz nennt die Portionen von Chefkoch. Kuchen mit Springform bleiben, wie Chefkoch sie angibt. Danach wie gewohnt die Zutaten zuordnen.

Kochbücher selbst kann Tellerplan nicht lesen, sie gibt es bei Chefkoch nur angemeldet; die Links kopierst du aus dem Kochbuch im Browser. Am schnellsten geht das mit einem kurzen Skript in der Konsole der Entwicklertools, siehe `docs/Datenpflege.md`, Abschnitt „Rezepte aus einem Chefkoch-Kochbuch“. Tellerplan nutzt die inoffizielle Schnittstelle von Chefkoch; ändert Chefkoch sie, kann der Import zeitweise ausfallen.

## Einfach Backen

Einstellungen → Importieren → „Rezepte von Einfach Backen“ (Verwalter): Links wie `https://www.einfachbacken.de/rezepte/bananenbrot` einfügen, je Zeile einer. Tellerplan liest die Rezeptseite und holt Titel, Portionen, Zutatenzeilen, Kochschritte und die Springform; die Kategorie ist „Dessert“, wenn sie in `recipe_categories` steht. Kommen in einem Rezept mehrere Formgrößen vor, bleibt die Springform leer. „1 Kuchen“ oder „1 Brot“ kommt als 1 Portion und wird nicht hochgerechnet; die Stückzahl steht oft im letzten Kochschritt, trag sie unter „Bearbeiten“ als Portionen ein. Nährwerte der Seite erscheinen nur zum Vergleich und nur, wenn die Portionen Stücke sind. Sonst gilt dasselbe wie bei Chefkoch: höchstens 20 Abrufe je Durchgang, vorhandene Rezepte bleiben unverändert. Meldet der Import „neuer Link“, das Rezept im Browser öffnen und den Link von dort nehmen.
