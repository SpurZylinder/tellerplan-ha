"""Art eines BLS-Eintrags: Zutat, Fertigprodukt, nur gegarte Zutat, Grundrezept, Gericht.

Genutzt von `bls_convert.py` für die Spalte `kind` der CSV. In den BLS-Gruppen B bis W
stehen Lebensmittel und ihre Garvarianten, in X und Y Rezepturen. Dort gilt ein Eintrag
als Gericht, solange keine Regel ihn als Grundrezept oder zubereitete Zutat erkennt.
"""

import re

INGREDIENT = "ingredient"  # Zutat zum Kochen: „Blumenkohl roh“, „Vollkornbrot“, „Tomatenmark“
PRODUCT = "product"  # fertig gekauft: Kuchen, Gebäck, Fertigsauce, Fertiggericht, Paniertes
PREPARED = "prepared"  # eine Zutat, nur gegart: „Hühnerei gekocht“, „Paprika gedünstet“
COMPONENT = "component"  # Grundrezept: Sauce, Dressing, Brühe, Teig, Füllung, Kompott
DISH = "dish"  # vollständiges Rezept: „Lasagne al forno“, „Linsen-Eintopf“

RECIPE_GROUPS = ("X", "Y")

_COOKED = re.compile(
    r"gekocht|gedünstet|geschmort|gebraten|gebacken|gegrillt|gedämpft|druckgedämpft"
    r"|pochiert|gegart|gargezogen|gratiniert|getoastet|erwärmt|frittiert|zubereitet"
)
# Garvariante in B bis W: vorletzte Stelle = Garart, letzte Stelle = Variante (nicht 0)
_COOKED_CODE = re.compile(r"[2-9][2-4]$")

# Saucen (X32 bis X39, X3A), Suppeneinlagen (X43, X4B3), rohe Teige (X9A6, Y8A8), Würzbutter (Y79)
_COMPONENT_CODE = re.compile(r"X3[2-9A]|X43|X4B3|X9A6|Y8A8|Y79")
_COMPONENT_NAME = re.compile(
    r"^\S*(kompott|mus)\b(?!.*sauce)"
    r"|^(\S*brühe|Grundsuppe \w+)( \((Huhn|Rind)\))?$"
    r"|selbstgemacht, roh$"
)
_COMPONENT_CODES = {
    "X412053",  # Rinderkraftbrühe
    "X413663",  # Doppelte Rinderkraftbrühe
    "X476512",  # Tsatsiki
    "X6A5000",  # Kartoffelteig
    "X8A1070",  # Reis-Schinkenfüllung für Gemüse
    "X8A1100",  # Sushi-Reis
    "X5A8040",  # Käsealternative Mozzarella-Art, vegan
    "Y038213",  # Bologneser Sauce
    "Y0A2040",  # Hackfleischfüllung
    "Y0A2050",  # Hackfleisch-Reisfüllung
    "Y0A2060",  # Hackfleischteig
    "Y6A1010",  # Thunfischaufstrich mit Mayonnaise
    "Y741952",  # Eierstich mit Kräutern
    "Y771140",  # Schnittlauchquark (Sahnequark)
    "Y771240",  # Schnittlauchquark (Magerquark)
    "Y771510",  # Kräuterquark
    "Y7A2000",  # Schafskäse-Dip
    "Y7A2010",  # Kochkäse
    "Y7A2020",  # Lachs-Dillcreme
    "Y7A3000",  # Basilikumbutter
    "Y7A3010",  # Zitronenbutter
    "Y860840",  # Vanillebuttercreme
    "Y860940",  # Buttercreme
    "Y8A2000",  # Mandelkrokant
    "Y8A3040",  # Heiße Himbeersauce
}

# Angaben, die aus einer gegarten Zutat noch kein Gericht machen
_PLAIN_ADDITION = re.compile(
    r" \([^)]*\)|,? (mit|in) (zerlassener )?(Butter|Petersilie|Salz)( geschwenkt)?$|,? ohne Sauce$"
)
# Weist auf mehrere Zutaten oder eine eigene Rezeptur hin
_COMBINED = re.compile(
    r" (mit|in|im|auf|und|aus|von|vom Rind) |gefüllt|paniert|mariniert|gratiniert|überbacken"
    r"|gespickt|provenzalisch|Art\b|bratling|puffer|pfannkuchen|Pfannkuchen|omelett|Omelett|plinsen"
    r"|Frikadelle|frikadelle|klößchen|küchlein|schmarren|klöße|Klöße|nudeln|Rösti|rösti"
    r"|Beefsteak|beefsteak|schnitten gesüßt|Haferbrat|Pfitzauf|Schaum|krapfen|keulchen"
    r"|Scheiterhaufen|michel|Nockerl|nockerl|Crepes|Falafel|soufflee|Geröstel|püree|Hack"
    r"|kroketten|taschen|Rouladen|roulade|Schaschlik|Gyros|Rührei .*mit|Karthäuser|Mehl"
    r"|snack|Polenta|Pannfisch|Knuspermüsli|Risotto|Auberginen-|Paprika-|Erbsen-|gericht"
    r"|Speck|Herzogin|Kümmel|gesüßt|kartoffeln|Leberknödel|Saumagen|spieße|Ragout|Backhendl"
)
_PREPARED_CODES = {
    "X432142",  # Teigwaren eifrei
    "X432252",  # Teigwaren eifrei
    "X434442",  # Weißbrotwürfel geröstet in Butter
    "X518233",  # Gemüsemischung gebraten
    "X518412",  # Karotten und Erbsen gedünstet
    "X551563",  # Auberginen-Tomaten-Paprikagemüse geschmort
    "X554043",  # Paprika-Tomaten-Gemüse gedünstet
    "X554543",  # Paprika-Gurkengemüse gedünstet
    "X562243",  # Karotten und Lauch gedünstet
    "X570653",  # Erbsen-Mais-Gemüse gedünstet
    "X5A7000",  # Antipasti von gegrillter Paprika
    "X5A9030",  # Röstzwiebeln
    "X610042",  # Salzkartoffeln
    "X612152",  # Petersilienkartoffeln
    "X631042",  # Kartoffelschnee
    "X641812",  # Butterkartoffeln
    "X654042",  # Pommes frites
    "X659012",  # Schupfnudeln gegart
    "X699312",  # Süßkartoffeln gedünstet
    "X699412",  # Folienkartoffeln gebacken
    "X6A1010",  # Kartoffeln mit Schale gekocht
    "X740162",  # Eierteigwaren mit Butterflöckchen
    "X7A1000",  # Eier-Frischteigwaren mit Basilikum
    "X820252",  # Butterreis
    "X860142",  # Reisrand
    "X986143",  # Polenta
    "X992133",  # Couscous mit Butter
    "X992163",  # Couscous
    "X9A2050",  # Polenta
    "Y111012",  # Rinderfilet mariniert, gebraten im Ofen
    "Y131132",  # Roastbeef gebraten im Ofen, ohne Sauce
    "Y160122",  # Rinderfilet gebraten im Ofen, ohne Sauce
    "Y161212",  # Rinderbraten ohne Sauce
    "Y184412",  # Rinderfilet gebraten im Ofen
    "Y211022",  # Kalbsfilet gebraten im Ofen
    "Y238023",  # Kalbsrücken gebraten im Ofen
    "Y260912",  # Kalbsbraten ohne Sauce
    "Y2A2000",  # Kalbshaxe gebraten im Ofen, ohne Sauce
    "Y311712",  # Schweinelende gebraten im Ofen
    "Y352212",  # Schweinebraten ohne Sauce
    "Y397812",  # Schweinebauch gebraten im Ofen
    "Y421233",  # Lammkoteletts mariniert, gegrillt
    "Y461132",  # Lammbraten ohne Sauce
    "Y516112",  # Hirschbraten ohne Sauce
    "Y527012",  # Rehkeule gebraten im Ofen
    "Y536212",  # Kaninchenbraten ohne Sauce
    "Y560312",  # Grillhähnchen
    "Y560322",  # Brathähnchen gebraten im Ofen
    "Y569122",  # Hähnchenschenkel/Hähnchenkeule, gebraten im Ofen
    "Y576312",  # Entenbrust gebraten im Ofen
    "Y611632",  # Brathering mariniert, abgetropft
    "Y612110",  # Rollmops mariniert, abgetropft
    "Y614533",  # Thunfischsteak mariniert, gegrillt
    "Y650732",  # Karpfen mariniert, gegrillt
    "Y687163",  # Schnecken im Sud gekocht
    "Y689132",  # Riesengarnelen mariniert, gegrillt
    "Y840853",  # Birnen im Sud gekocht
    "Y845163",  # Bratapfel ungefüllt gebacken
    "Y847650",  # Erdbeeren gezuckert
    "Y847750",  # Heidelbeeren gezuckert
    "Y847840",  # Himbeeren gezuckert
    "Y847950",  # Johannisbeeren gezuckert
    "Y849440",  # Grapefruit gezuckert
}
_DISH_CODES = {
    "X320712",  # Kohlrübensuppe püriert
    "X338653",  # Haschee mit Rinderhackfleisch von dunkler/brauner Grundsauce
    "X530143",  # Bayerisches Kraut gedünstet
    "X572212",  # Antipasti-Teller
    "X678112",  # Lippischer Pickert gebraten
    "X822212",  # Risi-Pisi
    "X891133",  # Nasi Goreng
    "X891212",  # Bami Goreng
    "X9A1060",  # Hirse-Gemüse-Bratlinge gebraten
    "Y025322",  # Studentenschnitzel
    "Y231322",  # Wiener Schnitzel gebraten
    "Y231632",  # Cordon bleu vom Kalb gebraten
    "Y291223",  # Ossobuco alla milanese
    "Y332532",  # Jägerschnitzel
    "Y332832",  # Cordon bleu vom Schwein gebraten
    "Y3A1000",  # Kasseler Pirogge
    "Y563112",  # Cordon bleu vom Hähnchen gebraten
    "Y670113",  # Aal grün
    "Y824463",  # Kirschplotzer
    "Y892142",  # Kartoffelbällchen
}


# Gebäck (Gruppe D) ist Fertigprodukt, außer was selbst wieder Zutat ist
_BAKING_INGREDIENT = re.compile(
    r"^(Blätterteig eifrei, roh|Pizzateig|Backerbsen|Backoblaten|Löffelbiskuits|Spekulatius"
    r"|Butterkekse/Butterplätzchen \(Mürbeteig\)$)|zwieback|^Zwieback"
)
_PRODUCT_CODE = re.compile(
    r"R91[01]0|R148|R92|R93|R94|R963|R9A"  # Fertigsaucen, Tortencremes, Brotaufstriche
    r"|Q99[89]"  # Salatcreme, Remoulade
    r"|E9[01]1|G850|G950|K850|H923"  # Ravioli in Sauce, Instantsuppen, Konservengerichte
    r"|H843|M255|M8213|M85[67]|F900|F957|F971"  # Desserts, Rote Grütze, Fruchtsoße
    r"|T81[357]900|T822|T824|T83[12]9|T93|T936|T940"  # Fisch in Sauce, paniert, im Backteig
    r"|U013100|U025100|U051100|V990100"  # rohe Frikadellen
    r"|U9316|U941|U9502|U980|U984|U990|V988"  # Fertiggerichte und Saucen in Konserven
    r"|W010|W236|W8501|W985"  # Pastetenteig, Fleischsalat, Schinkentorte
)
# Zubereitet, aber ohne eigenen Garvarianten-Code: „Entenpastete gebacken“
_PRODUCT_COOKED = re.compile(r"[CHUVW]")


def _is_product(code: str, name: str) -> bool:
    if code.startswith("D"):
        return not _BAKING_INGREDIENT.search(name)
    if _PRODUCT_CODE.match(code):
        return True
    return bool(_PRODUCT_COOKED.match(code) and re.search(r"gebacken|gebraten|frittiert", name))


def _recipe_kind(code: str, name: str) -> str:
    if code in _DISH_CODES:
        return DISH
    if code in _PREPARED_CODES:
        return PREPARED
    if code in _COMPONENT_CODES or _COMPONENT_CODE.match(code) or _COMPONENT_NAME.search(name):
        return COMPONENT
    plain = _PLAIN_ADDITION.sub("", name)
    if _COOKED.search(name) and not _COMBINED.search(plain):
        return PREPARED
    return DISH


def bls_kind(code: str, name: str) -> str:
    """Art des Eintrags aus BLS-Code und Lebensmittelbezeichnung."""
    if code.startswith(RECIPE_GROUPS):
        return _recipe_kind(code, name)
    if _COOKED_CODE.search(code) and _COOKED.search(name):
        return PREPARED
    if code == "C526000":  # Polenta gekocht
        return PREPARED
    return PRODUCT if _is_product(code, name) else INGREDIENT
