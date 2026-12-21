"""Collections (decision 0011) and ingredient names over all recipes (decision 0016)."""
import json
from collections import Counter

from fastapi import APIRouter, HTTPException

from app import ideas, similar
from app.db import run, tx
from app.models import CollectionIn, MergeIn
from app.recipes import ingredient_list, recipe_ingredients
from app.schema import DEFAULT_COLLECTION, ensure_collection
from app.shopping import merge_left_off, rebuild_list
from app.names import name_key

router = APIRouter()


# --- Collections ---------------------------------------------------------------

def get_collection(c, cid):
    row = run(c, "SELECT id,name FROM collections WHERE id=?", cid)
    if not row:
        raise HTTPException(404, "Sammlung nicht gefunden")
    if row[0]["name"].casefold() == DEFAULT_COLLECTION.casefold():
        raise HTTPException(400, f"„{DEFAULT_COLLECTION}“ kann nicht geändert werden")
    return row[0]


def memberships(r):
    """The casefolded names of all collections a recipe row is in: its own and also_in (decision 0071)."""
    return {(r["collection"] or "").casefold(), *(n.casefold() for n in json.loads(r["also_in"] or "[]"))}


@router.get("/api/collections")
def collections():
    """Collections with recipe count and up to 3 newest thumbnails; the default first, then by creation.
    An empty default collection is left out. A recipe counts in each of its collections; alone: the recipes
    that are in this collection only (they go to the default one when it is deleted)."""
    with tx() as c:
        cols = run(c, "SELECT id, name FROM collections ORDER BY name <> ?, id", DEFAULT_COLLECTION)
        rows = run(c, "SELECT collection, also_in, thumbnail FROM recipes ORDER BY id DESC")
    count, alone, thumbs = Counter(), Counter(), {}
    for r in rows:
        names = memberships(r)
        count.update(names)
        if len(names) == 1:
            alone.update(names)
        for n in names:
            if r["thumbnail"]:
                thumbs.setdefault(n, []).append(r["thumbnail"])
    out = []
    for col in cols:
        key = col["name"].casefold()
        if count[key] or key != DEFAULT_COLLECTION.casefold():
            out.append({**col, "count": count[key], "alone": alone[key], "thumbs": thumbs.get(key, [])[:3]})
    return out


@router.post("/api/collections")
def create_collection(b: CollectionIn):
    with tx(immediate=True) as c:
        if dup := run(c, "SELECT name FROM collections WHERE name=?", b.name):
            raise HTTPException(409, f"Die Sammlung „{dup[0]['name']}“ gibt es schon")
        cid = run(c, "INSERT INTO collections(name) VALUES(?)", b.name)
    return {"id": cid, "name": b.name}


@router.put("/api/collections/{cid}")
def rename_collection(cid: int, b: CollectionIn):
    """Rename and move its recipes along; a case-only rename of the same collection is allowed."""
    with tx() as c:
        old = get_collection(c, cid)
        if dup := run(c, "SELECT name FROM collections WHERE name=? AND id<>?", b.name, cid):
            raise HTTPException(409, f"Die Sammlung „{dup[0]['name']}“ gibt es schon")
        run(c, "UPDATE collections SET name=? WHERE id=?", b.name, cid)
        run(c, "UPDATE recipes SET collection=? WHERE collection=? COLLATE NOCASE", b.name, old["name"])
        for r in run(c, "SELECT id, also_in FROM recipes WHERE also_in IS NOT NULL"):
            also = json.loads(r["also_in"])
            renamed = [b.name if n.casefold() == old["name"].casefold() else n for n in also]
            if renamed != also:
                run(c, "UPDATE recipes SET also_in=? WHERE id=?", json.dumps(renamed, ensure_ascii=False), r["id"])
        ideas.rename_in_fill_options(c, old["name"], b.name)
    return {"id": cid, "name": b.name}


@router.delete("/api/collections/{cid}")
def delete_collection(cid: int):
    """Delete a collection. A recipe in other collections too stays there (the first of them becomes its own);
    a recipe only in this one moves to the default collection (decision 0071). moved: those."""
    with tx() as c:
        old = get_collection(c, cid)
        gone = old["name"].casefold()
        moved = 0
        for r in run(c, "SELECT id, collection, also_in FROM recipes"):
            also = json.loads(r["also_in"] or "[]")
            left = [n for n in also if n.casefold() != gone]
            main = r["collection"]
            if (main or "").casefold() == gone:
                if left:
                    main, left = left[0], left[1:]
                else:
                    main, moved = ensure_collection(c, DEFAULT_COLLECTION), moved + 1
            if main != r["collection"] or left != also:
                run(c, "UPDATE recipes SET collection=?, also_in=? WHERE id=?",
                    main, json.dumps(left, ensure_ascii=False) if left else None, r["id"])
        run(c, "DELETE FROM collections WHERE id=?", cid)
    return {"moved": moved}


# --- Ingredients (decision 0016) -----------------------------------------------

@router.get("/api/ingredients")
def ingredients():
    """Ingredient names over all recipes, case ignored: most used spelling, number of recipes, main category."""
    return ingredient_list()


@router.get("/api/ingredients/suggestions")
def ingredient_suggestions():
    """Groups of names that are probably the same ingredient, for the ingredients page."""
    return similar.suggestions(ingredient_list())


@router.post("/api/ingredients/merge")
def merge_ingredients(b: MergeIn):
    """Rename all given ingredients (case ignored) to target in every recipe, e.g. "Knoblauchzehen" → "Knoblauch".

    The merged ingredients take the category most used for them and the target. A name that is the target
    plus a variant ("Schmelzkäse light" → "Schmelzkäse") keeps the variant as note.
    """
    keys = {name_key(n) for n in b.names}
    target_key = name_key(b.target)
    with tx() as c:
        rows = recipe_ingredients(c)
        affected = [i for _, ings in rows for i in ings if name_key(i.get("name")) in keys | {target_key}]
        if not any((name_key(i["name"]) in keys) for i in affected):
            raise HTTPException(404, "Zutat nicht gefunden")
        category = Counter(i.get("category") or "Sonstiges" for i in affected).most_common(1)[0][0]
        changed = 0
        for rid, ings in rows:
            hit = False
            for i in ings:
                name = (i.get("name") or "").strip()
                if name_key(name) not in keys | {target_key}:
                    continue
                if name_key(name).startswith(target_key + " ") and name_key(name) != target_key:
                    variant = " ".join(name.split()[len(b.target.split()):])  # casefold may change length
                    i["note"] = f"{variant}, {i['note']}" if i.get("note") else variant
                i["name"], i["category"] = b.target, category
                hit = True
            if hit:
                run(c, "UPDATE recipes SET ingredients=? WHERE id=?", json.dumps(ings, ensure_ascii=False), rid)
                changed += 1
        # A product linked to one of the merged names now belongs to the target (if it has none); the same
        # for the links to the Ernährungstagebuch's products (decision 0042).
        for table in ("ingredient_products", "tracker_products"):
            if not run(c, f"SELECT 1 FROM {table} WHERE key=?", target_key):
                linked = run(c, f"SELECT product_id FROM {table} WHERE key IN ({','.join('?' * len(keys))}) "
                                "ORDER BY rowid LIMIT 1", *keys)
                if linked:
                    run(c, f"INSERT INTO {table}(key,name,product_id) VALUES(?,?,?)", target_key, b.target, linked[0]["product_id"])
        merge_left_off(c, keys - {target_key}, target_key, b.target)
        rebuild_list(c)
    return {"recipes": changed}
