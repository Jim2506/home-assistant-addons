"""Own recipes (decision 0039): which a person may see, and their items as stored."""
import json

from fastapi import HTTPException

import os
import shutil
import time

from app import config, products
from app.catalog import get_product
from app.product_data import photo_bytes, write_picture
from app.db import q, run
from app.models import RecipeIn
from app.nutrition import BASIS_KEYS, PORTION, portion_basis, recipe_out

VISIBLE = "(r.owner_id=? OR r.shared_all=1 OR EXISTS(SELECT 1 FROM recipe_shares s WHERE s.recipe_id=r.id AND s.person_id=?))"


def visible_recipes(me, ids=None):
    """The recipes this person may see (own and shared with them), or only those of ids."""
    if ids is not None and not ids:
        return []
    only = f" AND r.id IN ({','.join('?' * len(ids))})" if ids else ""
    rows = q("SELECT r.*, coalesce(p.name, 'Unbekannt') owner_name, "
             "EXISTS(SELECT 1 FROM recipe_favorites f WHERE f.recipe_id=r.id AND f.person_id=?) favorite "
             f"FROM recipes r LEFT JOIN persons p ON p.id=r.owner_id WHERE {VISIBLE}{only} ORDER BY r.name COLLATE NOCASE",
             me["id"], me["id"], me["id"], *(ids or ()))
    if not rows:
        return []
    marks = ",".join("?" * len(rows))
    items, shares = {}, {}
    for i in q(f"SELECT * FROM recipe_items WHERE recipe_id IN ({marks}) ORDER BY recipe_id, pos", *(r["id"] for r in rows)):
        items.setdefault(i["recipe_id"], []).append({**i, "basis": json.loads(i["basis"])})
    for s in q(f"SELECT recipe_id, person_id FROM recipe_shares WHERE recipe_id IN ({marks})", *(r["id"] for r in rows)):
        shares.setdefault(s["recipe_id"], []).append(s["person_id"])
    return [recipe_out(r, items.get(r["id"], []), me, shares.get(r["id"], ())) for r in rows]


def get_recipe(rid, me, own=False):
    found = visible_recipes(me, [rid])
    if not found:
        raise HTTPException(404, "Rezept nicht gefunden")
    if own and not found[0]["mine"]:
        raise HTTPException(403, f"Nur {found[0]['owner']['name']} kann dieses Rezept ändern.")
    return found[0]


def item_rows(b: RecipeIn, old):
    """Column values of the items: products as they are now; an item without product as it was saved."""
    rows = []
    for pos, i in enumerate(b.items):
        if i.quick is not None:  # no product: its values count as a whole, its weight as nothing (decision 0075)
            basis = portion_basis({k: getattr(i.quick, k, None) for k in products.NUTRIENTS})
            rows.append((pos, None, i.quick.name, None, None, i.amount, "portion", PORTION, 0, json.dumps(basis, ensure_ascii=False)))
            continue
        if i.product_id is None:
            kept = next((o for o in old if o["pos"] == i.item and o["product_id"] is None), None)
            if not kept:
                raise HTTPException(400, "Bitte für jede Zutat ein Produkt wählen.")
            name, brand, image, basis = kept["name"], kept["brand"], kept["image"], kept["basis"]
        else:
            p = get_product(i.product_id)
            name, brand, image, basis = p["name"], p["brand"], p["image"], {k: p[k] for k in BASIS_KEYS}
        if basis.get("kcal") is None:
            raise HTTPException(400, f"Für „{name}“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")
        if basis.get("per_portion"):  # a quick item kept as it was, with its new count
            rows.append((pos, None, name, brand, image, i.amount, "portion", PORTION, 0, json.dumps(basis, ensure_ascii=False)))
            continue
        per_unit = products.unit_grams(basis, i.unit, i.portion)
        if not per_unit:
            raise HTTPException(400, f"Für „{name}“ ist für diese Einheit kein Gewicht bekannt.")
        rows.append((pos, i.product_id, name, brand, image, i.amount, i.unit, i.portion if i.unit == "portion" else None,
                     round(i.amount * per_unit, 1), json.dumps(basis, ensure_ascii=False)))
    return rows


def recipe_photo(b: RecipeIn):
    """The new picture's bytes (checked before anything is stored), or None."""
    return photo_bytes(b.photo) if b.photo else None


def image_path(rid):
    return f"{config.THUMBS}/r{rid}.jpg"


def store_recipe_image(c, rid, data):
    write_picture(image_path(rid), data)  # removed again if the transaction rolls back (review BE-5)
    run(c, "UPDATE recipes SET image=? WHERE id=?", f"thumbs/r{rid}.jpg?v={time.time_ns() // 1_000_000}", rid)


def drop_recipe_image(c, rid):
    run(c, "UPDATE recipes SET image=NULL WHERE id=?", rid)
    try:
        os.remove(image_path(rid))
    except OSError:
        pass


def copy_recipe_image(c, rid, new):
    if os.path.isfile(image_path(rid)):
        shutil.copyfile(image_path(rid), image_path(new))
        run(c, "UPDATE recipes SET image=? WHERE id=?", f"thumbs/r{new}.jpg?v={time.time_ns() // 1_000_000}", new)


def save_items(c, rid, rows):
    run(c, "DELETE FROM recipe_items WHERE recipe_id=?", rid)
    for row in rows:
        run(c, "INSERT INTO recipe_items(recipe_id,pos,product_id,name,brand,image,amount,unit,portion,grams,basis) "
               "VALUES(?,?,?,?,?,?,?,?,?,?,?)", rid, *row)
