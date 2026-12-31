"""The shared products as stored here: search, reading, the general foods (the columns, pictures and writing a
product row are in the shared product_data.py; Open Food Facts lookups and EAN checks in products.py / off.py)."""
import json
import os
from datetime import date

from fastapi import HTTPException

from app import products
from app.db import q, run, tx
from app.nutrition import BASIS_KEYS
from app.product_data import ProductIn, jpeg_of, same_product, save_new_product, write_product

# General foods without a barcode (decision 0079): values per 100 g from the Bundeslebensmittelschlüssel 4.0 (Max
# Rubner-Institut, CC BY 4.0; bls_code per food), names with their other names after "/", the weight of a piece
# or a portion.
FOODS = os.path.join(os.path.dirname(__file__), "foods.json")


# --- Search by name: the own products (routes/products.py) and the Bundeslebensmittelschlüssel (bls.py) ---
PLURAL_ENDS = ("en", "n", "e", "s")  # "Tomaten" finds "Tomate", "Möhren" "Möhre/Karotte" (decision 0079)


def word_forms(word):
    """A search word and, for a German plural, the word without its ending (at least 4 letters stay)."""
    return [word, *(word[:-len(end)] for end in PLURAL_ENDS if word.endswith(end) and len(word) - len(end) >= 4)]


def word_in(word, text):
    return any(form in text for form in word_forms(word))


def name_rank(name, word):
    """0: the name, or one of its other names after "/" ("Möhre/Karotte"), is the word; 1: the name starts with
    it; 2: another name does; 3: the word is somewhere else."""
    parts, forms = [p.strip() for p in name.casefold().split("/")], word_forms(word)
    if any(p in forms for p in parts):
        return 0
    if any(parts[0].startswith(f) for f in forms):
        return 1
    return 2 if any(p.startswith(f) for p in parts[1:] for f in forms) else 3


def product_out(p, me=None):
    p = dict(p)
    p["portions"] = json.loads(p.get("portions") or "[]")
    if me:
        p["favorite"] = bool(q("SELECT 1 FROM favorites WHERE person_id=? AND product_id=?", me["id"], p["id"]))
    return p


def get_product(pid, me=None):
    rows = q("SELECT * FROM products WHERE id=?", pid)
    if not rows:
        raise HTTPException(404, "Produkt nicht gefunden")
    return product_out(rows[0], me)


def product_here(b: ProductIn):
    """(id, new): the same product already here, or this one added; a broken picture is left off."""
    try:
        picture = jpeg_of(b.model_copy(update={"image_url": None}))
    except HTTPException:
        picture = None
    with tx(immediate=True) as c:  # checked and inserted in one: someone may save the same one right now (BUG-085)
        pid = same_product(c, b)
        if pid is not None:
            return pid, False
        return write_product(c, b, picture), True


def recipes_follow(c, pid):
    """Recipes follow a changed product (unlike the diary): their items get its new name, picture and values,
    and the weight of a piece, package or portion as it is now; one whose portion is gone keeps its grams, as
    an amount in g (review NT-7)."""
    p = product_out(run(c, "SELECT * FROM products WHERE id=?", pid)[0])
    basis = {k: p[k] for k in BASIS_KEYS}
    for i in run(c, "SELECT recipe_id, pos, amount, unit, portion, grams FROM recipe_items WHERE product_id=?", pid):
        per_unit = products.unit_grams(basis, i["unit"], i["portion"])
        amount, unit, portion, grams = ((i["amount"], i["unit"], i["portion"], round(i["amount"] * per_unit, 1)) if per_unit
                                        else (i["grams"], "g", None, i["grams"]))
        run(c, "UPDATE recipe_items SET name=?, brand=?, image=?, basis=?, amount=?, unit=?, portion=?, grams=? "
               "WHERE recipe_id=? AND pos=?", p["name"], p["brand"], p["image"], json.dumps(basis, ensure_ascii=False),
            amount, unit, portion, grams, i["recipe_id"], i["pos"])


def food_record(p):
    """What a general food is made of, the same for a line of foods.json and a product row: compared to tell
    whether the household changed a product since it was shipped."""
    portions = p["portions"] if isinstance(p["portions"], list) else json.loads(p["portions"] or "[]")
    return {"name": p["name"], "piece_grams": p["piece_grams"], **{k: p[k] for k in products.NUTRIENTS},
            "portions": [{"name": x["name"], "grams": x["grams"]} for x in portions]}


def sync_foods(c):
    """Brings the general foods (decision 0079) to what foods.json ships now; runs at every start, outside the
    migrations, so new foods and corrected values reach installations too (decision 0081). foods_shipped holds,
    per food key, the product it became and what it was when last shipped:
    - a food not shipped before is added, unless a product without EAN has its name (that one is the household's)
      or, for a food of its own BLS code, a product picked in the BLS search has that code;
    - a food shipped before is updated only while its product is as shipped then: one the household edited,
      renamed or deleted stays as it is.
    Returns (added, updated)."""
    with open(FOODS, encoding="utf-8") as f:
        foods = json.load(f)
    shipped = {r["key"]: (r["product_id"], json.loads(r["record"]))
               for r in run(c, "SELECT key, product_id, record FROM foods_shipped")}
    have = {r["name"].casefold() for r in run(c, "SELECT name FROM products WHERE ean IS NULL")}
    added = updated = 0
    for food in foods:
        key, record = food["key"], food_record(food)
        pid, was = shipped.get(key, (None, None))
        if was == record:
            continue
        if key not in shipped:
            picked = "#" not in key and run(c, "SELECT 1 FROM products WHERE bls_code=?", food["bls_code"])
            if food["name"].casefold() not in have and not picked:
                pid = run(c, f"INSERT INTO products(name,piece_grams,{','.join(products.NUTRIENTS)},portions,source,created,bls_code) "
                             f"VALUES({','.join('?' * (len(products.NUTRIENTS) + 6))})",
                          food["name"], food["piece_grams"], *(food[k] for k in products.NUTRIENTS),
                          json.dumps(food["portions"], ensure_ascii=False), "generic", date.today().isoformat(), food["bls_code"])
                added += 1
        elif pid is not None and (row := run(c, "SELECT * FROM products WHERE id=?", pid)) and food_record(row[0]) == was:
            run(c, f"UPDATE products SET name=?,piece_grams=?,{','.join(k + '=?' for k in products.NUTRIENTS)},portions=? WHERE id=?",
                food["name"], food["piece_grams"], *(food[k] for k in products.NUTRIENTS),
                json.dumps(food["portions"], ensure_ascii=False), pid)
            recipes_follow(c, pid)
            updated += 1
        run(c, "INSERT INTO foods_shipped(key, product_id, record) VALUES(?,?,?) "
               "ON CONFLICT(key) DO UPDATE SET product_id=excluded.product_id, record=excluded.record",
            key, pid, json.dumps(record, ensure_ascii=False))
    return added, updated


def insert_product(b: ProductIn, until=None, or_same=False):
    return save_new_product(b, until, stored=copies_get_picture, or_same=or_same)


def copies_get_picture(c, pid):
    """A product's picture came after it was entered (decision 0106): the entries and recipe items saved meanwhile get
    it too. entries.updated stays, or a change waiting on a phone would be refused."""
    for table in ("entries", "recipe_items"):
        run(c, f"UPDATE {table} SET image=(SELECT image FROM products WHERE id=?) WHERE product_id=? AND image IS NULL", pid, pid)
