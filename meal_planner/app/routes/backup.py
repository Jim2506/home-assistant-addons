"""Backup: the Essensplaner's data as one JSON file (decisions 0029, 0065)."""
import base64
import json
import os
import time
from datetime import date

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app import config, guard, importer, link, state
from app.db import q, run, tx
from app.models import BACKUP_FORMAT, BackupIn
from app.product_store import PRODUCT_COLUMNS, jpeg_of, local_products, product_values, store_product_image
from app.recipes import facts_json, parse_recipe, recipe_values, seasons_json
from app.schema import DEFAULT_COLLECTION, also_in_json, ensure_collection
from app.shopping import ITEM_COLUMNS, LIST_RECIPE_COLUMNS, pantry_list, removed_recipes, restore_state
from app.tracker_bridge import MOVE_BATCH, checked_product, in_tracker, tracker_json
from app.names import name_key

router = APIRouter()


BACKUP_VERSION = 2


@router.get("/api/backup")
def export_backup():
    """Download of all recipes (with ratings, tags and pictures), collections, pantry staples, products, the
    plan, the shopping list, the nutrition estimates and the items added by hand (decision 0065). What only
    belongs to this installation stays out: the to-do sync, import jobs, the Claude log, settings."""
    recipes_out = []
    for r in q("SELECT * FROM recipes ORDER BY id"):
        parse_recipe(r)
        photo = None
        path = f"{config.THUMBS}/{r['id']}.jpg"
        if (r["thumbnail"] or "").startswith("thumbs/") and os.path.isfile(path):
            with open(path, "rb") as f:
                photo = base64.b64encode(f.read()).decode()
        recipes_out.append({k: r[k] for k in ("id", "title", "servings", "collection", "source_url", "ingredients",
                                               "steps", "tags", "rating", "notes", "facts", "seasons")}
                           | {"collection": r["collection"] or DEFAULT_COLLECTION, "servings_guessed": bool(r["servings_guessed"]),
                              "tidied": bool(r["tidied"]), "also_in": r["also_in"],
                              "photo": photo})
    products_out = tracker_products_out() if in_tracker() else local_products_out()
    data = {"format": BACKUP_FORMAT, "version": BACKUP_VERSION, "exported": date.today().isoformat(),
            "collections": [c["name"] for c in q("SELECT name FROM collections ORDER BY id")],
            "pantry": pantry_list(), "loose": [r["name"] for r in q("SELECT name FROM loose_ingredients ORDER BY name")],
            "recipes": recipes_out, "products": products_out, **planning_out()}
    return Response(json.dumps(data, ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="essensplaner-{date.today().isoformat()}.json"'})


def planning_out():
    """Plan, shopping list, estimates and items added by hand, as version 2 of the file has them."""
    plan = [{"id": p["id"], "day": p["day"], "recipe": p["recipe_id"], "servings": p["servings"], "leftover_of": p["leftover_of"],
             "meal": p["meal"], "title": p["title"], "thaw": json.loads(p["thaw"] or "[]")}
            for p in q("SELECT p.* FROM plan p WHERE p.recipe_id IS NULL OR EXISTS(SELECT 1 FROM recipes r WHERE r.id=p.recipe_id) "
                       "ORDER BY p.id")]
    items = [{**i, **{k: bool(i[k]) for k in ("to_taste", "checked", "manual", "cleared")}}
             for i in q(f"SELECT {ITEM_COLUMNS} FROM shopping ORDER BY id")]
    estimates = [{**{k: e[k] for k in ("name", "kcal", "protein", "carbs", "fat")}, "unit_grams": json.loads(e["unit_grams"] or "{}")}
                 for e in q("SELECT * FROM ingredient_estimates ORDER BY key")]
    return {"plan": plan,
            "shopping": {"recipes": removed_recipes(q(f"SELECT {LIST_RECIPE_COLUMNS} FROM shopping_recipes ORDER BY id")), "items": items},
            "estimates": estimates,
            "manual_history": q("SELECT name, count, category FROM manual_history ORDER BY count DESC, key")}


def restore_planning(c, b: BackupIn, recipe_ids):
    """Version 2's plan, list, estimates and items added by hand; recipe_ids: the file's recipe ids -> ids here.
    Adds only: a plan entry already here (same day, meal, recipe or title) is used as it is, an estimate already
    here stays, a count by hand takes the larger one. Returns the number of plan entries added."""
    for e in b.estimates:
        run(c, "INSERT OR IGNORE INTO ingredient_estimates(key,name,kcal,protein,carbs,fat,unit_grams) VALUES(?,?,?,?,?,?,?)",
            name_key(e.name), e.name, e.kcal, e.protein, e.carbs, e.fat, json.dumps(e.unit_grams, ensure_ascii=False))
    for m in b.manual_history:
        run(c, "INSERT INTO manual_history(key,name,count,category) VALUES(?,?,?,?) "
               "ON CONFLICT(key) DO UPDATE SET count=max(count, excluded.count), category=coalesce(category, excluded.category)",
            name_key(m.name), m.name, m.count, m.category)
    plan_ids, planned = {}, 0
    for p in sorted(b.plan, key=lambda p: p.id):  # a leftover comes after its cook day
        recipe = recipe_ids.get(p.recipe) if p.recipe is not None else None
        leftover_of = plan_ids.get(p.leftover_of) if p.leftover_of is not None else None
        if (p.recipe is not None and recipe is None) or (p.recipe is None and not p.title) \
                or (p.leftover_of is not None and leftover_of is None):
            continue  # its recipe or cook day isn't in the file
        title = None if recipe else p.title
        same = run(c, "SELECT id FROM plan WHERE day=? AND meal IS ? AND recipe_id IS ? AND title IS ? AND (leftover_of IS NULL)=?",
                   p.day.isoformat(), p.meal, recipe, title, int(leftover_of is None))
        if same:
            plan_ids[p.id] = same[0]["id"]
            continue
        plan_ids[p.id] = run(c, "INSERT INTO plan(day,recipe_id,servings,leftover_of,meal,title,thaw) VALUES(?,?,?,?,?,?,?)",
                             p.day.isoformat(), recipe, p.servings, leftover_of, p.meal, title,
                             json.dumps(p.thaw, ensure_ascii=False) if p.thaw and recipe else None)
        planned += 1
    on_list = [r.model_copy(update={"recipe_id": recipe_ids[r.recipe_id],
                                    "plan_id": None if r.plan_id is None else plan_ids[r.plan_id]})
               for r in b.shopping.recipes
               if r.recipe_id in recipe_ids and (r.plan_id is None or r.plan_id in plan_ids)]
    if on_list:  # a recipe on the list without plan entry is added only if it isn't there yet
        here = {(r["recipe_id"], r["servings"]) for r in run(c, "SELECT recipe_id, servings FROM shopping_recipes WHERE plan_id IS NULL")}
        on_list = [r for r in on_list if r.plan_id is not None or (r.recipe_id, r.servings) not in here]
    restore_state(c, on_list, b.shopping.items)
    return planned


def local_products_out():
    out = []
    for p in local_products():
        path = f"{config.THUMBS}/p{p['id']}.jpg"
        photo = None
        if p["image"] and os.path.isfile(path):
            with open(path, "rb") as f:
                photo = base64.b64encode(f.read()).decode()
        out.append({k: p[k] for k in (*PRODUCT_COLUMNS, "portions", "source")} | {"links": p["ingredients"], "photo": photo})
    return out


def tracker_products_out():
    """The products as the Ernährungstagebuch keeps them, with this add-on's links and their pictures
    (review MP-3): a backup made after the move restores them too. The general foods every installation has
    (decision 0079) only when an ingredient is linked to one."""
    links = {}
    for row in q("SELECT name, product_id FROM tracker_products ORDER BY name"):
        links.setdefault(row["product_id"], []).append(row["name"])
    out = []
    found = tracker_json("GET", "/api/link/products")
    for p in filter(None, map(checked_product, found if isinstance(found, list) else [])):
        if p["source"] == "generic" and p["id"] not in links:
            continue
        out.append({k: p.get(k) for k in (*PRODUCT_COLUMNS, "portions", "source")}
                   | {"links": links.get(p["id"], []), "photo": tracker_photo(p.get("image"))})
    return out


def tracker_photo(image):
    """base64 of a product picture in the Ernährungstagebuch ("thumbs/p7.jpg?v=..."), or None."""
    if not (image or "").startswith("thumbs/"):
        return None
    try:
        r = state.TRACKER.call("GET", "/" + image.split("?")[0], timeout=20)
    except link.Unavailable:
        return None
    return base64.b64encode(r.content).decode() if r.ok and r.content.startswith(b"\xff\xd8\xff") else None


def products_to_tracker(products):
    """Restoring while the products live in the Ernährungstagebuch: they go there (same EAN, or name and
    brand: the one there is used), as in the move; returns its ids in the order given."""
    ids = []
    for start in range(0, len(products), MOVE_BATCH):
        batch = products[start:start + MOVE_BATCH]
        body = [{**{k: getattr(p, k) for k in PRODUCT_COLUMNS}, "portions": [x.model_dump() for x in p.portions],
                 "source": p.source, "ref": start + i, "photo": p.photo} for i, p in enumerate(batch)]
        found = tracker_json("POST", "/api/link/products/import", json={"products": body}, timeout=60)["ids"]
        ids += [found[str(start + i)] for i in range(len(batch))]
    return ids


@router.post("/api/backup", max_body_size=guard.RESTORE_MAX)
def import_backup(b: BackupIn):
    """Add what a backup file has and this installation doesn't. A recipe already saved (same title and link)
    is skipped, so importing the same file twice changes nothing. Products go where they live now: here, or in
    the Ernährungstagebuch after the move (review MP-3); first, so a refusal there changes nothing here."""
    added = skipped = 0
    recipe_ids = {}  # the file's recipe ids -> ids here (added or already here)
    tracker_ids = products_to_tracker(b.products) if b.products and in_tracker() else None
    with tx(immediate=True) as c:
        existing = {(name_key(r["title"]), importer.normalize_url(r["source_url"])): r["id"]
                    for r in run(c, "SELECT id,title,source_url FROM recipes")}
        for name in b.collections:
            if name:
                ensure_collection(c, name)
        for name in b.pantry:
            run(c, "INSERT OR IGNORE INTO pantry(key,name) VALUES(?,?)", name_key(name), name)
        for name in b.loose:
            run(c, "INSERT OR IGNORE INTO loose_ingredients(key,name) VALUES(?,?)", name_key(name), name)
        photos = []
        for r in b.recipes:
            key = (name_key(r.title), importer.normalize_url(r.source_url))
            if key in existing:
                if r.id is not None:
                    recipe_ids[r.id] = existing[key]
                skipped += 1
                continue
            rid = existing[key] = run(
                c, "INSERT INTO recipes(title,servings,collection,source_url,ingredients,steps,tags,rating,notes,facts,servings_guessed,"
                   "tidied,also_in,seasons) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", *recipe_values(r, main := ensure_collection(c, r.collection)),
                json.dumps(r.tags or [], ensure_ascii=False), r.rating, r.notes or None, facts_json(r.facts), int(r.servings_guessed),
                int(bool(r.tidied)), also_in_json(c, r.also_in, main), seasons_json(r.seasons))
            if r.id is not None:
                recipe_ids[r.id] = rid
            if r.photo:
                photos.append((rid, r.photo))
            added += 1
        for rid, photo in photos:
            try:
                data = base64.b64decode(photo, validate=True)
            except ValueError:
                continue
            if data.startswith(b"\xff\xd8\xff") and len(data) <= config.PHOTO_MAX_BYTES:
                with open(f"{config.THUMBS}/{rid}.jpg", "wb") as f:
                    f.write(data)
                run(c, "UPDATE recipes SET thumbnail=? WHERE id=?", f"thumbs/{rid}.jpg?v={time.time_ns() // 1_000_000}", rid)
        if tracker_ids is not None:
            for p, pid in zip(b.products, tracker_ids, strict=True):
                for name in p.links:
                    run(c, "INSERT OR IGNORE INTO tracker_products(key,name,product_id) VALUES(?,?,?)", name_key(name), name, pid)
            state.tracker_products.changed()
        for p in (b.products if tracker_ids is None else ()):  # same EAN, or same name and brand: only the links are added
            same = (run(c, "SELECT id FROM products WHERE ean=?", p.ean) if p.ean else
                    run(c, "SELECT id FROM products WHERE ean IS NULL AND name=? COLLATE NOCASE AND "
                           "coalesce(brand,'')=? COLLATE NOCASE", p.name, p.brand or ""))
            if same:
                pid = same[0]["id"]
            else:
                pid = run(c, f"INSERT INTO products({','.join(PRODUCT_COLUMNS)},portions,source,created) "
                             f"VALUES({','.join('?' * (len(PRODUCT_COLUMNS) + 3))})", *product_values(p),
                          json.dumps([x.model_dump() for x in p.portions], ensure_ascii=False), p.source,
                          date.today().isoformat())
                try:
                    store_product_image(c, pid, jpeg_of(p.model_copy(update={"image_url": None})) if p.photo else None)
                except HTTPException:
                    pass  # broken picture in the file: product without picture
            for name in p.links:
                run(c, "INSERT OR IGNORE INTO ingredient_products(key,name,product_id) VALUES(?,?,?)", name_key(name), name, pid)
        planned = restore_planning(c, b, recipe_ids)
    return {"added": added, "skipped": skipped, "planned": planned}
