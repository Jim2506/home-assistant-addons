"""Diary entries (decision 0038): their stamps, columns, and the values of an entry to save."""
import json
import threading
from datetime import datetime, timedelta

from fastapi import HTTPException

from app import products
from app.catalog import get_product
from app.db import run
from app.models import EntryIn
from app.nutrition import BASIS_KEYS
from app.planner import planner_recipe
from app.profiles import profile_of, slot_at
from app.recipes import get_recipe

_last_stamp = [datetime.min]
_stamp_lock = threading.Lock()


def stamp():
    """An entry's "updated": to the microsecond and always later than the one before, so every change
    gives a new one (the app sends it back as base, decision 0045)."""
    with _stamp_lock:
        now = max(datetime.now(), _last_stamp[0] + timedelta(microseconds=1))
        _last_stamp[0] = now
    return now.isoformat(timespec="microseconds")


ENTRY_COLUMNS = ("person_id", "day", "time", "slot", "product_id", "recipe_id", "planner_recipe_id", "plan_id", "name", "brand",
                 "image", "amount", "unit", "portion", "grams", "basis", *products.NUTRIENTS)


def entry_out(e):
    e = dict(e)
    e["basis"] = json.loads(e["basis"]) if e.get("basis") else None
    e.pop("person_id", None)
    e["deleted"] = bool(e["deleted"])
    return e


def own_entry(c, me, eid):
    rows = run(c, "SELECT * FROM entries WHERE id=? AND person_id=?", eid, me["id"])
    return rows[0] if rows else None


def insert_entry(c, eid, v, updated):
    """A new entry with the column values v (ENTRY_COLUMNS)."""
    run(c, f"INSERT INTO entries(id,{','.join(ENTRY_COLUMNS)},deleted,updated) VALUES(?,{','.join('?' * len(ENTRY_COLUMNS))},0,?)",
        eid, *(v[k] for k in ENTRY_COLUMNS), updated)


def needs_planner(b: EntryIn, old):
    """Whether entry_values() will ask the Essensplaner for the recipe: a recipe of it entered anew."""
    return b.planner_recipe_id is not None and not (old and old["basis"] and old["planner_recipe_id"] == b.planner_recipe_id
                                                    and old["product_id"] is None and old["recipe_id"] is None)


def entry_values(b: EntryIn, me, old, planner=None):
    """Column values of an entry. A product's values are copied when it is first entered; later changes
    of the amount scale this copy, so editing the product doesn't rewrite the diary. planner: the Essensplaner's
    recipe, fetched before the transaction (review BE-3); asked for here only if it wasn't."""
    slot = b.slot or slot_at(b.time, profile_of(me["id"]))
    source = (b.product_id, b.recipe_id, b.planner_recipe_id)
    if sum(x is not None for x in source) > 1:
        raise HTTPException(400, "Ein Eintrag ist ein Produkt oder ein Rezept, nicht beides.")
    plan_id = old["plan_id"] if old else None  # recorded with "Gegessen?" in the Essensplaner: stays so
    # Neither product nor recipe: a quick entry, unless the entry has a copy of values to scale (its
    # product or recipe was deleted meanwhile).
    if source == (None, None, None) and not (old and old["basis"] and b.amount is not None):
        if not b.name or b.kcal is None:
            raise HTTPException(400, "Ein Schnelleintrag braucht einen Namen und kcal.")
        totals = {k: getattr(b, k, None) for k in products.NUTRIENTS}
        return dict(person_id=me["id"], day=b.day.isoformat(), time=b.time, slot=slot, product_id=None, recipe_id=None,
                    planner_recipe_id=None, plan_id=plan_id, name=b.name, brand=None, image=None, amount=None, unit=None,
                    portion=None, grams=None, basis=None, **{k: None if v is None else round(v, 1) for k, v in totals.items()})
    if b.amount is None:
        raise HTTPException(400, "Bitte eine Menge angeben.")
    same = old and old["basis"] and (old["product_id"], old["recipe_id"], old["planner_recipe_id"]) == source
    if same:
        basis, name, brand, image = json.loads(old["basis"]), old["name"], old["brand"], old["image"]
    elif b.planner_recipe_id is not None:
        r = planner or planner_recipe(b.planner_recipe_id)
        basis, name, brand, image = r["basis"], r["name"], None, r["image"]
    elif b.recipe_id is not None:
        r = get_recipe(b.recipe_id, me)
        basis, name, brand, image = r["basis"], r["name"], None, r["image"]
    else:
        p = get_product(b.product_id)
        basis, name, brand, image = {k: p[k] for k in BASIS_KEYS}, p["name"], p["brand"], p["image"]
    if basis.get("kcal") is None:
        raise HTTPException(400, f"Für „{name}“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")
    if basis.get("per_portion") and b.unit != "portion":  # its "100 g" are a portion (review NT-6)
        raise HTTPException(400, "Ein Rezept aus dem Essensplaner wird in Portionen eingetragen.")
    per_unit = products.unit_grams(basis, b.unit, b.portion)
    if not per_unit:
        raise HTTPException(400, "Für diese Einheit ist kein Gewicht bekannt.")
    grams = round(b.amount * per_unit, 1)
    return dict(person_id=me["id"], day=b.day.isoformat(), time=b.time, slot=slot, product_id=b.product_id,
                recipe_id=b.recipe_id, planner_recipe_id=b.planner_recipe_id, plan_id=plan_id, name=name, brand=brand,
                image=image, amount=b.amount, unit=b.unit, portion=b.portion if b.unit == "portion" else None,
                grams=None if basis.get("per_portion") else grams, basis=json.dumps(basis, ensure_ascii=False),
                **products.values_of(basis, grams))
