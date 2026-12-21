"""The shopping list and the pantry staples (decision 0027).

The list is driven by shopping_recipes; see .docs/decisions/0007-per-recipe-shopping-list.md.
"""
import json

from fastapi import APIRouter, HTTPException

from app import categories
from app.db import run, tx
from app.household import default_servings
from app.models import CheckByKeyIn, ItemEditIn, ItemIn, ListRecipeIn, ListServingsIn, PantryIn, RangeIn, RestoreIn
from app.names import name_key
from app.nutrition import linked_products, product_label
from app.shopping import (CAT_ORDER, FREQUENT_LIMIT, FREQUENT_MIN, ITEM_COLUMNS, LIST_RECIPE_COLUMNS, add_manual, excluded_json,
                          pantry_list, pantry_names, rebuild_list, removed_recipes, restore_state)

router = APIRouter()


@router.get("/api/shopping")
def shopping():
    """Recipes on the list plus visible items (categories in store-walk order, not alphabetical).
    pantry: pantry staples the list recipes need but that were left off, as a reminder to check them.
    frequent: items often added by hand that aren't on the list (decision 0030)."""
    with tx() as c:
        recipes_on_list = run(
            c,
            "SELECT s.id,s.plan_id,s.recipe_id,s.servings,s.excluded,r.title,r.thumbnail,p.day FROM shopping_recipes s "
            "JOIN recipes r ON r.id=s.recipe_id LEFT JOIN plan p ON p.id=s.plan_id "
            "ORDER BY p.day IS NULL, p.day, s.id",
        )
        items = run(c, "SELECT id,name,amount,unit,category,category_pending,note,to_taste,checked,manual FROM shopping "
                       "WHERE cleared=0")
        staples = pantry_names(c)
        history = run(c, "SELECT key,name FROM manual_history WHERE count>=? ORDER BY count DESC, name", FREQUENT_MIN)
    on_list = {name_key(i["name"]) for i in items}
    frequent = [h["name"] for h in history if h["key"] not in on_list][:FREQUENT_LIMIT]
    items.sort(key=lambda i: (i["checked"], CAT_ORDER.get(i["category"], len(CAT_ORDER)), name_key(i["name"])))
    reminder = {}
    for r in recipes_on_list:
        r["excluded"] = json.loads(r["excluded"] or "[]")
        reminder.update((k, staples[k]) for k in r["excluded"] if k in staples)
    linked = linked_products()  # the product to buy, shown under the item (decision 0066)
    for i in items:
        i["product"] = product_label(linked.get(name_key(i["name"])))
    return {"recipes": recipes_on_list, "items": items,
            "pantry": sorted(reminder.values(), key=str.casefold), "frequent": frequent}


@router.post("/api/shopping/recipes")
def add_list_recipe(b: ListRecipeIn):
    with tx(immediate=True) as c:  # the same plan entry twice at once (double tap): one list recipe
        if b.plan_id is not None:
            p = run(c, "SELECT id,recipe_id,servings,leftover_of,thaw FROM plan WHERE id=?", b.plan_id)
            if not p:
                raise HTTPException(404, "Planeintrag nicht gefunden")
            if p[0]["leftover_of"]:
                raise HTTPException(400, "Reste werden nicht eingekauft: das Rezept steht am Kochtag auf der Liste")
            if p[0]["recipe_id"] is None:
                raise HTTPException(400, "Ein Eintrag ohne Rezept hat nichts zum Einkaufen")
            existing = run(c, "SELECT id FROM shopping_recipes WHERE plan_id=?", b.plan_id)
            if existing:
                return {"id": existing[0]["id"]}
            lid = run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(?,?,?,?)",
                      p[0]["id"], p[0]["recipe_id"], b.servings or p[0]["servings"],
                      excluded_json(c, p[0]["recipe_id"], b.excluded, p[0]["thaw"]))
        elif b.recipe_id is not None:
            r = run(c, "SELECT servings FROM recipes WHERE id=?", b.recipe_id)
            if not r:
                raise HTTPException(404, "Rezept nicht gefunden")
            lid = run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(NULL,?,?,?)",
                      b.recipe_id, b.servings or default_servings(c, r[0]["servings"]), excluded_json(c, b.recipe_id, b.excluded))
        else:
            raise HTTPException(400, "Planeintrag oder Rezept nötig")
        rebuild_list(c)
    return {"id": lid}


@router.post("/api/shopping/recipes/range")
def add_list_range(b: RangeIn):
    """Put all plan entries in [start, end) on the list that aren't on it yet, without their
    pantry staples. Leftover entries are skipped: their cook day buys for them."""
    with tx() as c:
        entries = run(c, "SELECT p.id,p.recipe_id,p.servings,p.thaw FROM plan p WHERE p.day>=? AND p.day<? "
                         "AND p.recipe_id IS NOT NULL AND p.leftover_of IS NULL "
                         "AND NOT EXISTS (SELECT 1 FROM shopping_recipes s WHERE s.plan_id=p.id)",
                      b.start.isoformat(), b.end.isoformat())
        ids = [run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(?,?,?,?)",
                   p["id"], p["recipe_id"], p["servings"], excluded_json(c, p["recipe_id"], None, p["thaw"]))
               for p in entries]
        rebuild_list(c)
    return {"added": len(entries), "ids": ids}


@router.put("/api/shopping/recipes/{lid}")
def set_list_servings(lid: int, b: ListServingsIn):
    """Servings to buy and/or left-off ingredients for one recipe on the list; the plan entry
    keeps its own servings."""
    with tx() as c:
        row = run(c, "SELECT id,recipe_id FROM shopping_recipes WHERE id=?", lid)
        if not row:
            raise HTTPException(404, "Rezept ist nicht auf der Einkaufsliste")
        if b.servings:
            run(c, "UPDATE shopping_recipes SET servings=? WHERE id=?", b.servings, lid)
        if b.excluded is not None:
            run(c, "UPDATE shopping_recipes SET excluded=? WHERE id=?", excluded_json(c, row[0]["recipe_id"], b.excluded), lid)
        rebuild_list(c)
    return {"ok": True}


# --- Pantry (decision 0027) ----------------------------------------------------

@router.get("/api/pantry")
def pantry():
    """Pantry staples: unticked by default when a recipe goes on the list."""
    return pantry_list()


@router.put("/api/pantry")
def set_pantry(b: PantryIn):
    with tx() as c:
        if b.have:
            run(c, "INSERT OR REPLACE INTO pantry(key,name) VALUES(?,?)", name_key(b.name), b.name)
        else:
            run(c, "DELETE FROM pantry WHERE key=?", name_key(b.name))
    return pantry_list()


@router.delete("/api/shopping/recipes/{lid}")
def del_list_recipe(lid: int):
    """Answers the removed recipe and the state of the derived items, for undo (restore)."""
    with tx() as c:
        gone = run(c, f"SELECT {LIST_RECIPE_COLUMNS} FROM shopping_recipes WHERE id=?", lid)
        items = run(c, f"SELECT {ITEM_COLUMNS} FROM shopping WHERE manual=0 AND (checked=1 OR cleared=1)")
        run(c, "DELETE FROM shopping_recipes WHERE id=?", lid)
        rebuild_list(c)
    return {"ok": True, "recipes": removed_recipes(gone), "items": items}


@router.post("/api/shopping/restore")
def restore_list(b: RestoreIn):
    """Undo of a removal (decision 0048): recipes not on the list again (and whose plan entry and recipe
    still exist) come back, manual items not on the list come back, derived items get their state back."""
    with tx(immediate=True) as c:
        restore_state(c, b.recipes, b.items)
    return {"ok": True}


@router.post("/api/shopping")
def add_item(b: ItemIn):
    """An item by hand: the category known for its name, else it waits to be sorted in (decision 0077)."""
    name = b.name.strip()
    if not name:
        raise HTTPException(400, "Name fehlt")
    category = categories.known().get(name_key(name))
    with tx() as c:
        return {"id": add_manual(c, name, category)}


@router.put("/api/shopping/item")
def edit_item(b: ItemEditIn):
    """Change an item of the list, all its units (decision 0077). A category goes for the name everywhere (the
    list, the recipes, what is learned). A new quantity makes the item one added by hand with that quantity;
    what the recipes ask for is hidden like a cleared item and comes back only if they ask for more later."""
    key = name_key(b.name)
    with tx(immediate=True) as c:
        rows = [r for r in run(c, "SELECT id,name,amount,unit,category,note,checked,manual FROM shopping WHERE cleared=0")
                if name_key(r["name"]) == key]
        if not rows:
            raise HTTPException(404, "Artikel ist nicht auf der Einkaufsliste")
        lead = next((r for r in rows if not r["manual"]), rows[0])
        if b.category:
            categories.set_category(c, lead["name"], b.category)
        if {"amount", "unit"} & b.model_fields_set:
            notes = ", ".join(dict.fromkeys(n for r in rows for n in (r["note"] or "").split(", ") if n)) or None
            for r in rows:
                if r["manual"]:
                    run(c, "DELETE FROM shopping WHERE id=?", r["id"])
                else:
                    run(c, "UPDATE shopping SET cleared=1 WHERE id=?", r["id"])
            run(c, "INSERT INTO shopping(name,amount,unit,category,note,checked,manual) VALUES(?,?,?,?,?,?,1)",
                lead["name"], b.amount, b.unit, b.category or lead["category"], notes, int(all(r["checked"] for r in rows)))
    return {"ok": True}


@router.delete("/api/shopping/checked")
def clear_checked():
    """Manual checked items are deleted; derived ones are hidden (see rebuild_list). The app keeps what it
    removed for undo (restore), also offline."""
    with tx() as c:
        run(c, "DELETE FROM shopping WHERE checked=1 AND manual=1")
        run(c, "UPDATE shopping SET cleared=1 WHERE checked=1 AND manual=0")
    return {"ok": True}


@router.delete("/api/shopping")
def clear_list():
    """Empty the whole list: recipes and all items. Answers what was removed, for undo (restore)."""
    with tx() as c:
        recipes = run(c, f"SELECT {LIST_RECIPE_COLUMNS} FROM shopping_recipes ORDER BY id")
        items = run(c, f"SELECT {ITEM_COLUMNS} FROM shopping")
        run(c, "DELETE FROM shopping_recipes")
        run(c, "DELETE FROM shopping")
    return {"ok": True, "recipes": removed_recipes(recipes), "items": items}


@router.post("/api/shopping/check")
def check_by_key(b: CheckByKeyIn):
    """Used by the frontend's offline queue (decision 0010). Case-insensitive name match,
    exact unit match; updating nothing is not an error (item may be gone meanwhile)."""
    key = name_key(b.name)
    with tx() as c:
        rows = run(c, "SELECT id,name FROM shopping WHERE unit IS ?", b.unit or None)
        ids = [r["id"] for r in rows if name_key(r["name"]) == key]
        c.executemany("UPDATE shopping SET checked=? WHERE id=?", [(int(b.checked), i) for i in ids])
    return {"updated": len(ids)}
