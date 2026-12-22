"""Builds the Ernährungstagebuch's food data from the Bundeslebensmittelschlüssel (decision 0079, 0080).

Source: Max Rubner-Institut (2025): Bundeslebensmittelschlüssel (BLS), Version 4.0 – Deutsche
Nährstoffdatenbank. Karlsruhe. DOI: 10.25826/Data20251217-134202-0. Licence CC BY 4.0
(https://www.blsdb.de/download). Values per 100 g are taken as they are, rounded: kcal (ENERCC), protein
(PROT625), carbohydrates (CHO, available: without fibre, as on EU labels), fat, saturated fat (FASAT), sugar,
fibre (FIBT), salt (NACL). "<LOD", "<LOQ" (below the limit of detection or quantification) and "TR" (traces)
count as 0; "-" (not determined) stays empty.

Erratum to BLS 4.0 (Max Rubner-Institut, status August 2026), the parts that touch these values:
- 3: the energy of 411 foods counts their available oligosaccharides (OLSAC) twice, once in CHO and once more
  with 2 kcal/g; their kcal here are ENERCC - 2 * OLSAC.
- 6: the fat of raw anchovy (T104100) is too high, and so is the energy of the 16 foods made with it; the
  erratum gives no corrected value, so these 17 are left out (SKIPPED).

Writes
- nutrition_tracker/app/foods.json: the general foods below, seeded as products (names with their other names
  after "/", piece weights, portions);
- nutrition_tracker/app/bls.json.gz: every food of the table, [code, name, kcal, ...], for the BLS search.

Usage: pip install openpyxl; python tools/bls.py path/to/BLS_4_0_Daten_2025_DE.xlsx
"""
import gzip
import json
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "nutrition_tracker" / "app"
COLUMNS = {"ENERCC": "kcal", "PROT625": "protein", "CHO": "carbs", "FAT": "fat", "FASAT": "saturated_fat",
           "SUGAR": "sugar", "FIBT": "fiber", "NACL": "salt"}
KEYS = tuple(COLUMNS.values())
REQUIRED = ("kcal", "protein", "carbs", "fat")
# Erratum 6: Sardelle roh and the foods made with it (appendix 7.7)
SKIPPED = {"T104100", "T104162", "T104172", "T104182", "T104400", "T104702", "T860100", "W278400", "X295460",
           "X328453", "X3A7030", "X702233", "X740833", "X740862", "X912363", "X915113", "X915233"}

# (German name with other names after "/", key, grams per piece or None, [(portion, grams)]). The key is the BLS
# code, with "#2" for a second food of the same code; it names the food for good (catalog.sync_foods keeps a
# shipped food up to date by it, decision 0081): never change or reuse a key, add new foods with new ones.
FOODS = [
 # Obst
 ("Apfel", "F110100", 180, []),
 ("Banane", "F503100", 120, []),
 ("Birne", "F130100", 180, []),
 ("Orange/Apfelsine", "F603100", 150, []),
 ("Mandarine", "F606100", 70, []),
 ("Clementine", "F607100", 75, []),
 ("Kiwi", "F514100", 75, []),
 ("Erdbeeren", "F301100", None, [("Schale", 250)]),
 ("Weintrauben", "F310100", None, [("Handvoll", 80)]),
 ("Mango", "F516100", 300, []),
 ("Ananas", "F501100", None, [("Scheibe", 80)]),
 ("Heidelbeeren/Blaubeeren", "F304100", None, [("Handvoll", 60)]),
 ("Himbeeren", "F302100", None, [("Handvoll", 60)]),
 ("Brombeeren", "F303100", None, [("Handvoll", 60)]),
 ("Kirschen", "F211100", 8, []),
 ("Pfirsich", "F203100", 150, []),
 ("Nektarine", "F202100", 140, []),
 ("Aprikose/Marille", "F201100", 35, []),
 ("Pflaumen/Zwetschgen", "F220100", 40, []),
 ("Wassermelone", "F535100", None, [("Scheibe", 300)]),
 ("Honigmelone", "F533100", None, [("Scheibe", 200)]),
 ("Zitrone", "F601100", 100, []),
 ("Limette", "F602100", 65, []),
 ("Grapefruit", "F604100", 300, []),
 ("Avocado", "F502100", 150, []),
 ("Granatapfel", "F506100", 250, []),
 ("Feigen", "F505100", 50, []),
 ("Rhabarber", "F081100", None, []),
 ("Datteln, getrocknet", "F504400", 8, []),
 ("Rosinen", "F840100", None, [("EL", 15)]),
 # Gemüse
 ("Lauch/Porree", "G470100", 200, []),
 ("Tomate", "G561100", 120, []),
 ("Cherrytomaten/Cocktailtomaten", "G561100#2", 15, []),  # BLS has one tomato
 ("Gurke/Salatgurke", "G520100", 400, []),
 ("Möhre/Karotte", "G620100", 80, []),
 ("Zwiebel", "G480100", 80, []),
 ("Rote Zwiebel", "G480100#2", 80, []),  # BLS has one onion
 ("Frühlingszwiebel/Lauchzwiebel", "G482100", 15, []),
 ("Schalotte", "G485100", 25, []),
 ("Knoblauch", "G490100", None, [("Zehe", 4)]),
 ("Kartoffeln", "K110100", 150, []),
 ("Kartoffeln, gekocht", "K110132", 150, []),
 ("Süßkartoffel/Batate", "K420100", 250, []),
 ("Brokkoli", "G312100", None, [("Röschen", 15)]),
 ("Blumenkohl", "G311100", None, [("Röschen", 15)]),
 ("Paprika, rot", "G543100", 160, []),
 ("Paprika, gelb", "G542100", 160, []),
 ("Paprika, grün", "G541100", 160, []),
 ("Spitzpaprika", "G543100#2", 100, []),  # values of red bell pepper; BLS has no own entry
 ("Zucchini", "G582100", 250, []),
 ("Aubergine", "G510100", 300, []),
 ("Spinat", "G211100", None, [("Handvoll", 30)]),
 ("Champignons", "K701100", 20, []),
 ("Kürbis/Hokkaido", "G581000", None, []),
 ("Rotkohl/Blaukraut", "G341100", None, []),
 ("Weißkohl/Weißkraut", "G342100", None, []),
 ("Spitzkohl", "G344100", None, []),
 ("Wirsing", "G343100", None, []),
 ("Rosenkohl", "G332100", 15, []),
 ("Grünkohl", "G322100", None, []),
 ("Kohlrabi", "G331100", 250, []),
 ("Sauerkraut", "G345100", None, []),
 ("Knollensellerie", "G660100", None, []),
 ("Staudensellerie/Bleichsellerie", "G220100", 40, []),
 ("Fenchel", "G430100", 250, []),
 ("Spargel", "G450100", 30, []),
 ("Grüne Bohnen", "G710100", None, []),
 ("Erbsen", "G760100", None, []),
 ("Mais (Dose)", "G570902", None, [("Dose", 285)]),
 ("Rote Bete/Rote Rübe", "G613100", 120, []),
 ("Radieschen", "G691100", 8, []),
 ("Rettich", "G680100", None, []),
 ("Pastinake", "G640100", 120, []),
 ("Kopfsalat", "G105100", None, [("Portion", 50)]),
 ("Eisbergsalat", "G103100", None, [("Portion", 50)]),
 ("Feldsalat/Rapunzel", "G104100", None, [("Portion", 50)]),
 ("Rucola/Rauke", "G130100", None, [("Handvoll", 20)]),
 ("Chicorée", "G101100", 120, []),
 ("Mangold", "G230100", None, []),
 ("Ingwer", "R211200", None, [("Stück (2 cm)", 10)]),
 ("Chili/Pfefferschote", "G554100", 10, []),
 ("Petersilie", "G250100", None, [("Bund", 30)]),
 ("Basilikum", "G061000", None, [("Bund", 20)]),
 ("Schnittlauch", "G081100", None, [("Bund", 20)]),
 ("Oliven, grün", "H510802", 4, []),
 ("Tomaten (Dose)", "G568900", None, [("Dose", 400)]),
 ("Passierte Tomaten", "R161200", None, [("Packung", 500)]),
 ("Tomatenmark", "R160000", None, [("EL", 15)]),
 # Hülsenfrüchte, Getreide, Brot
 ("Linsen, getrocknet", "H725100", None, []),
 ("Rote Linsen, getrocknet", "H730000", None, []),
 ("Kichererbsen, gekocht", "G770432", None, []),
 ("Kidneybohnen (Dose)", "H742902", None, [("Dose", 250)]),
 ("Weiße Bohnen, gekocht", "H740132", None, []),
 ("Tofu", "H861000", None, []),
 ("Reis, roh", "C352000", None, []),
 ("Reis, gekocht", "C352032", None, []),
 ("Vollkornreis, roh", "C351000", None, []),
 ("Nudeln, roh", "E401000", None, []),
 ("Nudeln, gekocht", "E401032", None, []),
 ("Vollkornnudeln, roh", "E510000", None, []),
 ("Gnocchi", "K270000", None, []),
 ("Haferflocken", "C133000", None, [("EL", 10)]),
 ("Couscous, roh", "C119200", None, []),
 ("Bulgur, roh", "C119100", None, []),
 ("Quinoa, roh", "C118000", None, []),
 ("Hirse, roh", "C332000", None, []),
 ("Weizenmehl (Type 405)", "C214100", None, [("EL", 10)]),
 ("Vollkornmehl", "C211000", None, [("EL", 10)]),
 ("Brötchen/Semmel", "B511000", 55, []),
 ("Vollkornbrötchen", "B401000", 60, []),
 ("Vollkornbrot", "B101000", None, [("Scheibe", 50)]),
 ("Roggenmischbrot", "B271000", None, [("Scheibe", 50)]),
 ("Toastbrot", "B314000", None, [("Scheibe", 25)]),
 ("Baguette", "B781200", None, [("Scheibe", 30)]),
 ("Brezel/Laugengebäck", "B723000", 90, []),
 ("Croissant", "D771600", 60, []),
 ("Popcorn", "C533000", None, []),
 # Eier, Milch
 ("Ei", "E111100", 60, []),
 ("Ei, gekocht", "E111132", 60, []),
 ("Milch 3,5 %", "M111300", None, [("Glas", 200)]),
 ("Milch 1,5 %", "M111200", None, [("Glas", 200)]),
 ("Buttermilch", "M150000", None, [("Glas", 200)]),
 ("Naturjoghurt 3,5 %", "M141300", None, [("Becher", 150)]),
 ("Joghurt 1,5 %", "M141200", None, [("Becher", 150)]),
 ("Magerquark", "M713100", None, [("Becher", 250)]),
 ("Quark 20 %", "M713300", None, [("Becher", 250)]),
 ("Skyr", "M710100", None, [("Becher", 150)]),
 ("Körniger Frischkäse/Hüttenkäse", "M711100", None, [("Becher", 200)]),
 ("Butter", "Q630000", None, [("TL", 5)]),
 ("Sahne/Schlagsahne", "M173800", None, [("EL", 15)]),
 ("Saure Sahne/Sauerrahm", "M172500", None, [("EL", 15)]),
 ("Schmand", "M172700", None, [("EL", 15)]),
 ("Crème fraîche", "M176800", None, [("EL", 15)]),
 ("Mozzarella", "M032100", None, [("Kugel", 125)]),
 ("Feta/Schafskäse", "M012200", None, []),
 ("Parmesan", "M306400", None, [("EL gerieben", 5)]),
 ("Gouda", "M402600", None, [("Scheibe", 20)]),
 # Fleisch, Fisch
 ("Hähnchenbrust", "V416100", None, []),
 ("Putenbrust", "V486100", None, []),
 ("Rinderhackfleisch", "U010100", None, []),
 ("Hackfleisch, gemischt", "U050100", None, []),
 ("Schweinefilet", "U611100", None, []),
 ("Kochschinken", "W424000", None, [("Scheibe", 20)]),
 ("Lachs", "T410100", None, []),
 ("Thunfisch (Dose, im eigenen Saft)", "T121902", None, [("Dose", 150)]),
 ("Kabeljau/Dorsch", "T204100", None, []),
 ("Garnelen/Shrimps", "T753100", None, []),
 # Nüsse, Samen, Fette, Süßes, Sonstiges
 ("Walnüsse", "H120100", None, [("Handvoll", 25)]),
 ("Mandeln", "H210100", None, [("Handvoll", 25)]),
 ("Haselnüsse", "H130100", None, [("Handvoll", 25)]),
 ("Cashewkerne", "H170100", None, [("Handvoll", 25)]),
 ("Erdnüsse, geröstet", "H110600", None, [("Handvoll", 25)]),
 ("Sonnenblumenkerne", "H430100", None, [("EL", 10)]),
 ("Kürbiskerne", "H310100", None, [("EL", 10)]),
 ("Leinsamen", "H410100", None, [("EL", 10)]),
 ("Chiasamen", "H480100", None, [("EL", 10)]),
 ("Sesam", "H420100", None, [("EL", 10)]),
 ("Olivenöl", "Q120000", None, [("EL", 10)]),
 ("Rapsöl", "Q180000", None, [("EL", 10)]),
 ("Kokosmilch", "H154000", None, [("Dose", 400)]),
 ("Zucker", "S111000", None, [("TL", 4)]),
 ("Honig", "S120000", None, [("TL", 7)]),
 ("Ahornsirup", "S151100", None, [("EL", 20)]),
 ("Zartbitterschokolade", "S560000", None, [("Rippe", 10)]),
 ("Erdnussbutter/Erdnusscreme", "H880200", None, [("EL", 15)]),
 ("Senf, mittelscharf", "R132000", None, [("TL", 5)]),
 ("Tomatenketchup", "R141100", None, [("EL", 15)]),
 ("Wasser", "N110000", None, [("Glas", 250)]),
]


def value(v, key):
    if isinstance(v, str) and (v.startswith("<") or v == "TR"):
        return 0 if key == "kcal" else 0.0  # below the limit of detection or quantification, traces
    if v in (None, "", "-"):
        return None  # not determined
    return round(float(v)) if key == "kcal" else round(float(v), 1)


def read_table(xlsx):
    """{code: {name, kcal, ...}} of the BLS file."""
    import openpyxl

    rows = openpyxl.load_workbook(xlsx, read_only=True).worksheets[0].iter_rows(values_only=True)
    head = next(rows)
    codes = {h.split(" ")[0]: i for i, h in enumerate(head) if h and "[" in h}
    col = {COLUMNS[c]: i for c, i in codes.items() if c in COLUMNS}
    assert set(col) == set(KEYS), col
    olsac = codes["OLSAC"]
    table = {}
    for r in rows:
        if not r[0] or r[0] in SKIPPED:
            continue
        food = {"name": r[1].strip(), **{k: value(r[i], k) for k, i in col.items()}}
        if isinstance(r[olsac], (int, float)) and r[olsac] > 0 and isinstance(r[col["kcal"]], (int, float)):
            food["kcal"] = round(r[col["kcal"]] - 2 * r[olsac])  # erratum 3: oligosaccharides counted twice
        table[r[0]] = food
    assert not SKIPPED & {f[1].split("#")[0] for f in FOODS}
    return table


def main(xlsx):
    table = read_table(xlsx)
    names = [f[0].casefold() for f in FOODS]
    assert len(names) == len(set(names)), "a name twice"
    assert len({f[1] for f in FOODS}) == len(FOODS), "a key twice"
    lines = []
    for name, key, piece, portions in FOODS:
        code = key.split("#")[0]
        food = {"name": name, "key": key, "bls_code": code, **{k: table[code][k] for k in KEYS}, "piece_grams": piece,
                "portions": [{"name": n, "grams": g} for n, g in portions]}
        assert all(food[k] is not None for k in REQUIRED), name
        lines.append(json.dumps(food, ensure_ascii=False))
    (APP / "foods.json").write_text("[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8", newline="\n")
    rows = [[code, f["name"], *(f[k] for k in KEYS)] for code, f in sorted(table.items())
            if all(f[k] is not None for k in REQUIRED)]
    data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    with open(APP / "bls.json.gz", "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as f:
        f.write(data)  # mtime 0: the same table gives the same file
    print(f"{len(lines)} general foods, {len(rows)} of {len(table)} BLS foods")


if __name__ == "__main__":
    main(sys.argv[1])
