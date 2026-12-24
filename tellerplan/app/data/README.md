# Daten

## bls_4_0.csv

Auszug aus dem Bundeslebensmittelschlüssel (BLS) 4.0: BLS-Code, Lebensmittelbezeichnung und
sieben Nährwerte pro 100 g (kcal, Eiweiß, Fett, verfügbare Kohlenhydrate, Ballaststoffe, Zucker,
Salz). Angaben unter der Nachweisgrenze („TR“, „<LOD“, „<LOQ“) sind als 0 übernommen, unbekannte
Werte („-“) als leer.

Die Spalte `kind` ist eine eigene Einteilung (nicht aus dem BLS), Regeln in `tools/bls_kinds.py`:

| kind | Bedeutung | Beispiel |
| --- | --- | --- |
| `ingredient` | Zutat zum Kochen | Blumenkohl roh, Vollkornbrot, Tomatenmark |
| `product` | fertig gekauft: Gebäck, Fertigsauce, Fertiggericht | Marmorkuchen, Remoulade |
| `prepared` | eine Zutat, nur gegart | Eier gekocht, Paprika gedünstet |
| `component` | Grundrezept: Sauce, Dressing, Brühe, Teig, Kompott | Bechamelsauce |
| `dish` | vollständiges Rezept | Lasagne al forno |

In der Datenbank bleiben nur Einträge mit `ingredient`: Migration `0005` spielt alles ein, `0023`
entfernt den Rest, soweit er nicht schon genutzt wird. Die Spalte selbst steht nicht in der Datenbank.

- Quelle: Max Rubner-Institut (2025): Bundeslebensmittelschlüssel (BLS), Version 4.0 –
  Deutsche Nährstoffdatenbank, https://blsdb.de
- Lizenz: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de)
- Änderungen: Auswahl von Spalten, eigene Spalte `kind`, Umwandlung von Excel nach CSV, Sortierung nach BLS-Code

Erzeugt mit `tools/bls_convert.py`; eingespielt durch die Migrationen `0005` und `0023`.
