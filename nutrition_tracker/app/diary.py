"""Diary entries (decision 0038): their stamps, columns, and the values of an entry to save."""
import json
import sqlite3
import threading
from datetime import datetime, timedelta

from fastapi import HTTPException

from app import products
from app.catalog import get_product
from app.db import run
from app.models import EntryIn
from app.nutrition import BASIS_KEYS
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


class PlannerNeeded(Exception):
    """The Essensplaner's recipe is needed after all; it is never asked while the write lock is held (BUG-147)."""


def needs_planner(b: EntryIn, old):
    """Whether entry_values() needs the recipe from the Essensplaner: a recipe of it entered anew."""
    return b.planner_recipe_id is not None and not (old and old["basis"] and old["planner_recipe_id"] == b.planner_recipe_id
                                                    and old["product_id"] is None and old["recipe_id"] is None)


def entry_values(b: EntryIn, me, old, planner=None):
    """Column values of an entry. A product's values are copied when it is first entered; later changes
    of the amount scale this copy, so editing the product doesn't rewrite the diary. planner: the Essensplaner's
    recipe, fetched before the transaction (review BE-3), or its 404 when there is a fallback; PlannerNeeded if it
    is needed and wasn't fetched."""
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
                    portion=None, grams=None, basis=None, **{k: None if v is None else products.tenths(v) for k, v in totals.items()})
    if b.amount is None:
        raise HTTPException(400, "Bitte eine Menge angeben.")
    same = old and old["basis"] and (old["product_id"], old["recipe_id"], old["planner_recipe_id"]) == source
    if same:
        basis, name, brand, image = json.loads(old["basis"]), old["name"], old["brand"], old["image"]
    else:
        try:
            if isinstance(planner, HTTPException):  # the Essensplaner's refusal, asked before the transaction
                raise planner
            if b.planner_recipe_id is not None:
                if planner is None:
                    raise PlannerNeeded
                r = planner
                basis, name, brand, image = r["basis"], r["name"], None, r["image"]
            elif b.recipe_id is not None:
                r = get_recipe(b.recipe_id, me)
                basis, name, brand, image = r["basis"], r["name"], None, r["image"]
            else:
                p = get_product(b.product_id)
                basis, name, brand, image = {k: p[k] for k in BASIS_KEYS}, p["name"], p["brand"], p["image"]
        except HTTPException as e:
            # Deleted before this change arrived (entered offline, BUG-017, BUG-043): the values the phone sent,
            # without the product or recipe, as entries keep them when it is deleted later.
            if e.status_code != 404 or b.fallback is None:
                raise
            f = b.fallback
            basis, name, brand, image = json.loads(f.basis.stored()), f.name, f.brand, None
            b = b.model_copy(update={"product_id": None, "recipe_id": None, "planner_recipe_id": None})
    if basis.get("kcal") is None:
        raise HTTPException(400, f"Für „{name}“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")
    if basis.get("per_portion") and b.unit != "portion":  # its "100 g" are a portion (review NT-6)
        raise HTTPException(400, f"Für „{name}“ ist kein Gewicht bekannt. Bitte in Portionen eintragen.")
    per_unit = products.unit_grams(basis, b.unit, b.portion)
    if not per_unit:
        raise HTTPException(400, "Für diese Einheit ist kein Gewicht bekannt.")
    grams = products.tenths(b.amount * per_unit)
    return dict(person_id=me["id"], day=b.day.isoformat(), time=b.time, slot=slot, product_id=b.product_id,
                recipe_id=b.recipe_id, planner_recipe_id=b.planner_recipe_id, plan_id=plan_id, name=name, brand=brand,
                image=image, amount=b.amount, unit=b.unit, portion=b.portion if b.unit == "portion" else None,
                grams=None if basis.get("per_portion") else grams, basis=json.dumps(basis, ensure_ascii=False),
                **products.values_of(basis, grams))


def sent_again(b: EntryIn, v, old):
    """Whether old holds what b gives (v). An entry stored before BUG-150 has its tenths from round(): one with a
    basis is compared by what they are computed from, a quick entry with what round() made of the values sent."""
    if v["basis"]:
        return all(v[k] == old[k] for k in ENTRY_COLUMNS if k not in ("grams", *products.NUTRIENTS))
    before = {k: round(x, 1) for k in products.NUTRIENTS if (x := getattr(b, k, None)) is not None}
    return all(old[k] in (v[k], before.get(k, v[k])) for k in ENTRY_COLUMNS)


def refuse_outdated(b: EntryIn, old):
    if old and b.base is not None and b.base != old["updated"]:
        raise HTTPException(409, "Der Eintrag wurde inzwischen auf einem anderen Gerät "
                                 + ("gelöscht." if old["deleted"] else "geändert."))


def save_entry(c, me, eid, b: EntryIn, planner=None):
    """Creates or changes an entry; the id is made by the app. Sending the same entry again changes nothing.
    A deleted entry comes back (undo), unless the change was made from an older state (base): then it
    was changed or deleted on another device meanwhile, and the newer state wins (409). planner: as for
    entry_values."""
    if run(c, "SELECT 1 FROM entries WHERE id=? AND person_id<>?", eid, me["id"]):
        raise HTTPException(409, "Diese Eintrags-ID ist schon vergeben.")
    old = own_entry(c, me, eid)
    try:
        v = entry_values(b, me, old, planner)
    except PlannerNeeded:
        refuse_outdated(b, old)  # another item by now, so not the same entry sent again: no need to ask
        raise
    # Sent again (the answer got lost): nothing to do. A change made from the current state is none that was sent before.
    if old and not old["deleted"] and (all(v[k] == old[k] for k in ENTRY_COLUMNS)
                                       or b.base != old["updated"] and sent_again(b, v, old)):
        return entry_out(old)
    refuse_outdated(b, old)
    now = stamp()
    try:
        run(c, f"INSERT INTO entries(id,{','.join(ENTRY_COLUMNS)},deleted,updated) VALUES(?,{','.join('?' * len(ENTRY_COLUMNS))},0,?) "
               f"ON CONFLICT(id) DO UPDATE SET {','.join(f'{k}=excluded.{k}' for k in ENTRY_COLUMNS)},deleted=0,updated=excluded.updated",
            eid, *(v[k] for k in ENTRY_COLUMNS), now)
    except sqlite3.IntegrityError:  # brought back while the plan entry was recorded again
        raise HTTPException(409, "Diese Mahlzeit ist schon als gegessen eingetragen.") from None
    return entry_out(own_entry(c, me, eid))


def bulk_change(c, me, b):
    """Deletes, restores, moves or copies entries of the person (models.BulkIn) → {changed, entries}."""
    now = stamp()
    rows = {e["id"]: e for e in run(c, f"SELECT * FROM entries WHERE person_id=? AND id IN ({','.join('?' * len(b.ids))})",
                                    me["id"], *b.ids)}
    if b.action in ("delete", "restore"):
        for eid in rows:  # a meal recorded with "Gegessen?" comes back only if it wasn't recorded again
            run(c, "UPDATE entries SET deleted=?, updated=? WHERE id=? AND NOT (?=0 AND plan_id IS NOT NULL AND EXISTS("
                   "SELECT 1 FROM entries x WHERE x.person_id=entries.person_id AND x.plan_id=entries.plan_id AND x.deleted=0))",
                int(b.action == "delete"), now, eid, int(b.action == "delete"))
        back = run(c, f"SELECT * FROM entries WHERE deleted=0 AND updated=? AND id IN ({','.join('?' * len(rows))})",
                   now, *rows) if b.action == "restore" and rows else []
        return {"changed": len(rows), "entries": [entry_out(e) for e in back]}
    if b.action == "move":
        if not b.day and not b.slot:
            raise HTTPException(400, "Bitte einen Tag oder eine Mahlzeit wählen.")
        for e in rows.values():
            run(c, "UPDATE entries SET day=?, slot=?, updated=? WHERE id=?",
                b.day.isoformat() if b.day else e["day"], b.slot or e["slot"], now, e["id"])
        changed = list(rows)
    else:
        if not b.day:
            raise HTTPException(400, "Bitte einen Tag wählen.")
        if not b.new_ids or len(b.new_ids) != len(b.ids) or len(set(b.new_ids)) != len(b.new_ids):
            raise HTTPException(400, "Für jede Kopie wird eine neue ID gebraucht.")
        changed = []
        for old_id, new_id in zip(b.ids, b.new_ids, strict=True):
            e = rows.get(old_id)
            taken = run(c, "SELECT person_id FROM entries WHERE id=?", new_id)
            if not e or e["deleted"] or taken:  # already copied (sent twice) or nothing to copy
                if taken and taken[0]["person_id"] == me["id"]:
                    changed.append(new_id)
                continue
            copy = {**e, "day": b.day.isoformat(), "slot": b.slot or e["slot"], "plan_id": None}
            insert_entry(c, new_id, copy, now)
            changed.append(new_id)
    entries = run(c, f"SELECT * FROM entries WHERE id IN ({','.join('?' * len(changed))})", *changed) if changed else []
    return {"changed": len(changed), "entries": [entry_out(e) for e in entries]}
