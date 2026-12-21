"""Backup: all recipes as one JSON file (decision 0029)."""
import base64
import json
import os
import time
from datetime import date

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app import config, importer, link, state
from app.db import q, run, tx
from app.models import BACKUP_FORMAT, BackupIn
from app.product_store import PRODUCT_COLUMNS, jpeg_of, local_products, product_values, store_product_image
from app.recipes import facts_json, parse_recipe, recipe_values
from app.schema import ensure_collection
from app.shopping import pantry_list
from app.tracker_bridge import MOVE_BATCH, checked_product, in_tracker, tracker_json
from app.names import name_key

router = APIRouter()


@router.get("/api/backup")
def export_backup():
    """Download of all recipes (with ratings, tags and pictures), collections and pantry staples."""
    recipes_out = []
    for r in q("SELECT * FROM recipes ORDER BY id"):
        parse_recipe(r)
        photo = None
        path = f"{config.THUMBS}/{r['id']}.jpg"
        if (r["thumbnail"] or "").startswith("thumbs/") and os.path.isfile(path):
            with open(path, "rb") as f:
                photo = base64.b64encode(f.read()).decode()
        recipes_out.append({k: r[k] for k in ("title", "servings", "collection", "source_url", "ingredients",
                                               "steps", "tags", "rating", "notes", "facts")} | {"photo": photo})
    products_out = tracker_products_out() if in_tracker() else local_products_out()
    data = {"format": BACKUP_FORMAT, "version": 1, "exported": date.today().isoformat(),
            "collections": [c["name"] for c in q("SELECT name FROM collections ORDER BY id")],
            "pantry": pantry_list(), "recipes": recipes_out, "products": products_out}
    return Response(json.dumps(data, ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="essensplaner-{date.today().isoformat()}.json"'})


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
    (review MP-3): a backup made after the move restores them too."""
    links = {}
    for row in q("SELECT name, product_id FROM tracker_products ORDER BY name"):
        links.setdefault(row["product_id"], []).append(row["name"])
    out = []
    found = tracker_json("GET", "/api/link/products")
    for p in filter(None, map(checked_product, found if isinstance(found, list) else [])):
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


@router.post("/api/backup")
def import_backup(b: BackupIn):
    """Add the recipes of a backup file. A recipe already saved (same title and link) is skipped,
    so importing the same file twice changes nothing. Products go where they live now: here, or in the
    Ernährungstagebuch after the move (review MP-3); first, so a refusal there changes nothing here."""
    added = skipped = 0
    tracker_ids = products_to_tracker(b.products) if b.products and in_tracker() else None
    with tx() as c:
        existing = {(name_key(r["title"]), importer.normalize_url(r["source_url"]))
                    for r in run(c, "SELECT title,source_url FROM recipes")}
        for name in b.collections:
            if name:
                ensure_collection(c, name)
        for name in b.pantry:
            run(c, "INSERT OR IGNORE INTO pantry(key,name) VALUES(?,?)", name_key(name), name)
        photos = []
        for r in b.recipes:
            key = (name_key(r.title), importer.normalize_url(r.source_url))
            if key in existing:
                skipped += 1
                continue
            existing.add(key)
            rid = run(c, "INSERT INTO recipes(title,servings,collection,source_url,ingredients,steps,tags,rating,notes,facts) "
                         "VALUES(?,?,?,?,?,?,?,?,?,?)", *recipe_values(r, ensure_collection(c, r.collection)),
                      json.dumps(r.tags or [], ensure_ascii=False), r.rating, r.notes or None, facts_json(r.facts))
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
    return {"added": added, "skipped": skipped}
