"""Backup: one person's diary as one JSON file (decision 0065).

The file holds what belongs to the person who downloads it (entries, profile, measurements, own recipes,
favourites) and all products, which everyone shares. Restoring adds to the person who restores it, so a
file moves to another installation or another HA user; nothing already here is overwritten.
"""
import base64
import json
import os
from datetime import date, datetime

from fastapi import APIRouter
from fastapi.responses import Response

from app import config, guard, products
from app.catalog import product_here
from app.product_data import PRODUCT_COLUMNS, photo_bytes
from app.db import run, tx
from app.diary import ENTRY_COLUMNS, insert_entry, stamp
from app.models import BACKUP_FORMAT, BackupIn
from app.persons import Person
from app.planner import planner_plan
from app.recipes import image_path, store_recipe_image

router = APIRouter()

PROFILE_COLUMNS = ("height_cm", "start_weight", "target_weight", *products.MACROS, "noon_from", "evening_from")


def photo_of(image, path):
    """base64 of a stored picture ("thumbs/..."), or None."""
    if not (image or "").startswith("thumbs/") or not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


@router.get("/api/backup")
def export_backup(me: Person):
    """Download of the person's data and all products. Deleted entries, recent searches and the sensors stay out."""
    with tx() as c:
        profile = run(c, "SELECT * FROM profiles WHERE person_id=?", me["id"])
        products_out = [{**{k: p[k] for k in ("id", *PRODUCT_COLUMNS, "source")}, "portions": json.loads(p["portions"] or "[]"),
                         "photo": photo_of(p["image"], f"{config.THUMBS}/p{p['id']}.jpg")}
                        for p in run(c, "SELECT * FROM products ORDER BY id")]
        recipes = run(c, "SELECT * FROM recipes WHERE owner_id=? ORDER BY id", me["id"])
        own = {r["id"] for r in recipes}
        items, shares = {}, {}
        for i in run(c, "SELECT i.* FROM recipe_items i JOIN recipes r ON r.id=i.recipe_id WHERE r.owner_id=? ORDER BY i.recipe_id, i.pos",
                     me["id"]):
            items.setdefault(i["recipe_id"], []).append(
                {**{k: i[k] for k in ("name", "brand", "amount", "unit", "portion", "grams")}, "product": i["product_id"],
                 "basis": json.loads(i["basis"])})
        for s in run(c, "SELECT s.* FROM recipe_shares s JOIN recipes r ON r.id=s.recipe_id WHERE r.owner_id=?", me["id"]):
            shares.setdefault(s["recipe_id"], []).append(s["person_id"])
        entries = [{**{k: e[k] for k in ENTRY_COLUMNS if k not in ("person_id", "product_id", "recipe_id", "basis")},
                    "id": e["id"], "product": e["product_id"], "recipe": e["recipe_id"] if e["recipe_id"] in own else None,
                    "basis": json.loads(e["basis"]) if e["basis"] else None}
                   for e in run(c, "SELECT * FROM entries WHERE person_id=? AND deleted=0 ORDER BY day, time", me["id"])]
        data = {
            "format": BACKUP_FORMAT, "version": 1, "exported": date.today().isoformat(), "person": me["name"],
            "profile": {**{k: profile[0][k] for k in ("height_cm", "start_weight", "target_weight", "noon_from", "evening_from")},
                        "goals": {k: profile[0][k] for k in products.MACROS}} if profile else None,
            "products": products_out,
            "favorites": [f["product_id"] for f in run(c, "SELECT product_id FROM favorites WHERE person_id=?", me["id"])],
            "recipes": [{**{k: r[k] for k in ("id", "name", "servings", "total_grams")}, "shared_all": bool(r["shared_all"]),
                         "shared_with": shares.get(r["id"], []), "items": items.get(r["id"], []),
                         "photo": photo_of(r["image"], image_path(r["id"]))}
                        for r in recipes if items.get(r["id"])],
            "recipe_favorites": [f["recipe_id"] for f in run(c, "SELECT recipe_id FROM recipe_favorites WHERE person_id=?", me["id"])
                                 if f["recipe_id"] in own],
            "entries": entries,
            "measurements": run(c, "SELECT kind, day, value FROM measurements WHERE person_id=? ORDER BY kind, day", me["id"]),
        }
    return Response(json.dumps(data, ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="ernaehrungstagebuch-{date.today().isoformat()}.json"'})


def plan_entries_for(entries):
    """The Essensplaner's plan entries with a recipe on the days of the file's "Gegessen?"-able entries, by day;
    {} if there are none or it can't be asked (the entries then come without their plan entry)."""
    days = sorted({e.day for e in entries if e.planner_recipe_id is not None})
    plan = {}
    start = days[0] if days else None
    while start is not None:
        found = planner_plan(start, 366)
        if found is None:
            return {}
        for p in found:
            plan.setdefault(p["day"], []).append(p)
        start = next((d for d in days if (d - start).days >= 366), None)
    return plan


def plan_entry_of(e, plan, taken):
    """The plan entry a restored entry was recorded for (decision 0075): the same id, day and recipe as in the
    file (the same installation); else on its day one with its name (plan or recipe ids differ after a move)."""
    here = [p for p in plan.get(e.day.isoformat(), []) if p["id"] not in taken]
    return (next((p for p in here if p["id"] == e.plan_id and p["recipe_id"] == e.planner_recipe_id), None)
            or next((p for p in here if p["title"].casefold() == e.name.casefold()), None))


@router.post("/api/backup", max_body_size=guard.RESTORE_MAX)
def import_backup(b: BackupIn, me: Person):
    """Add a backup file to this person. Products already here (same EAN, or name and brand) are used as they
    are; an own recipe of the same name stays; entries already here (same id) stay; a measurement of a day
    already here stays; the profile only comes in if this person has none yet."""
    counts = dict.fromkeys(("entries", "recipes", "products", "measurements", "linked"), 0)
    now = datetime.now().isoformat(timespec="seconds")
    photos = {r.id: photo_bytes(r.photo) for r in b.recipes if r.photo}  # checked before anything is stored
    plan = plan_entries_for(b.entries)  # outside the transaction: it asks the Essensplaner
    with tx(immediate=True) as c:
        product_ids = {}
        for p in b.products:
            product_ids[p.id], new = product_here(p)
            counts["products"] += new
        images = {r["id"]: r["image"] for r in run(c, "SELECT id, image FROM products")}

        def image_of(ref, image):
            """A product's picture here (ids differ); an Essensplaner picture as it was; else none."""
            if ref in product_ids:
                return images.get(product_ids[ref])
            return image if (image or "").startswith("planner/") else None

        if b.profile and not run(c, "SELECT 1 FROM profiles WHERE person_id=?", me["id"]):
            p = b.profile
            run(c, f"INSERT INTO profiles(person_id,{','.join(PROFILE_COLUMNS)}) VALUES(?{',?' * len(PROFILE_COLUMNS)})", me["id"],
                p.height_cm, p.start_weight, p.target_weight, *(getattr(p.goals, k) for k in products.MACROS), p.noon_from, p.evening_from)

        recipe_ids = {}
        mine = {r["name"].casefold(): r["id"] for r in run(c, "SELECT id, name FROM recipes WHERE owner_id=?", me["id"])}
        persons = {r["id"] for r in run(c, "SELECT id FROM persons WHERE id<>?", me["id"])}
        for r in b.recipes:
            if r.name.casefold() in mine:
                recipe_ids[r.id] = mine[r.name.casefold()]
                continue
            rid = recipe_ids[r.id] = mine[r.name.casefold()] = run(
                c, "INSERT INTO recipes(owner_id,name,servings,total_grams,shared_all,created,updated) VALUES(?,?,?,?,?,?,?)",
                me["id"], r.name, r.servings, r.total_grams, int(r.shared_all), now, now)
            for pos, i in enumerate(r.items):
                run(c, "INSERT INTO recipe_items(recipe_id,pos,product_id,name,brand,image,amount,unit,portion,grams,basis) "
                       "VALUES(?,?,?,?,?,?,?,?,?,?,?)", rid, pos, product_ids.get(i.product), i.name, i.brand,
                    image_of(i.product, None), i.amount, i.unit, i.portion, i.grams, i.basis.stored())
            for pid in dict.fromkeys(r.shared_with):  # the same HA users, if they use the tracker here
                if pid in persons:
                    run(c, "INSERT OR IGNORE INTO recipe_shares(recipe_id,person_id) VALUES(?,?)", rid, pid)
            if r.id in photos:
                store_recipe_image(c, rid, photos[r.id])
            counts["recipes"] += 1

        for ref in b.favorites:
            if ref in product_ids:
                run(c, "INSERT OR IGNORE INTO favorites(person_id,product_id) VALUES(?,?)", me["id"], product_ids[ref])
        for ref in b.recipe_favorites:
            if ref in recipe_ids:
                run(c, "INSERT OR IGNORE INTO recipe_favorites(person_id,recipe_id) VALUES(?,?)", me["id"], recipe_ids[ref])

        taken = {r["plan_id"] for r in run(c, "SELECT plan_id FROM entries WHERE person_id=? AND deleted=0 AND plan_id IS NOT NULL",
                                           me["id"])}
        for e in b.entries:
            if run(c, "SELECT 1 FROM entries WHERE id=?", e.id):
                continue
            v = {**e.model_dump(include={"time", "slot", "planner_recipe_id", "name", "brand", "amount", "unit", "portion", "grams",
                                         *products.NUTRIENTS}),
                 "person_id": me["id"], "day": e.day.isoformat(), "product_id": product_ids.get(e.product),
                 "recipe_id": recipe_ids.get(e.recipe), "plan_id": None, "image": image_of(e.product, e.image),
                 "basis": e.basis.stored() if e.basis else None}
            if e.planner_recipe_id is not None and (p := plan_entry_of(e, plan, taken)):
                v |= {"plan_id": p["id"], "planner_recipe_id": p["recipe_id"]}
                taken.add(p["id"])
                counts["linked"] += 1
            insert_entry(c, e.id, v, stamp())
            counts["entries"] += 1

        for m in b.measurements:
            counts["measurements"] += c.execute(
                "INSERT OR IGNORE INTO measurements(person_id,kind,day,value,updated) VALUES(?,?,?,?,?)",
                (me["id"], m.kind, m.day.isoformat(), m.value, now)).rowcount
    return counts
