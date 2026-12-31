"""Favourites and recent items."""
import json
from datetime import datetime

from fastapi import APIRouter

from app import products
from app.catalog import get_product, product_out
from app.db import q, run, tx
from app.models import SearchedIn, Slot
from app.persons import Person
from app.recipes import visible_recipes

router = APIRouter()

SEARCHED_KEPT = 10
RECENT_SHOWN = 20
OTHERS_SHOWN = 10


@router.get("/api/favorites")
def favorites(me: Person):
    return [product_out(p) | {"favorite": True} for p in q(
        "SELECT p.* FROM favorites f JOIN products p ON p.id=f.product_id WHERE f.person_id=? "
        "ORDER BY p.name COLLATE NOCASE", me["id"])]


@router.put("/api/favorites/{pid}")
def add_favorite(pid: int, me: Person):
    with tx(immediate=True) as c:  # checked, then marked: someone may delete the product right now (BUG-149)
        get_product(pid)
        run(c, "INSERT OR IGNORE INTO favorites(person_id, product_id) VALUES(?,?)", me["id"], pid)
    return {"ok": True}


@router.delete("/api/favorites/{pid}")
def remove_favorite(pid: int, me: Person):
    q("DELETE FROM favorites WHERE person_id=? AND product_id=?", me["id"], pid)
    return {"ok": True}


@router.post("/api/searched")
def add_searched(b: SearchedIn, me: Person):
    """A product chosen from a search, for "Zuletzt gesucht"; only the last few are kept."""
    with tx(immediate=True) as c:  # checked, then stored: someone may delete the product right now (BUG-149)
        get_product(b.product_id)
        run(c, "INSERT OR REPLACE INTO searched(person_id, product_id, at) VALUES(?,?,?)",
            me["id"], b.product_id, datetime.now().isoformat(timespec="milliseconds"))
        run(c, "DELETE FROM searched WHERE person_id=? AND product_id NOT IN "
               "(SELECT product_id FROM searched WHERE person_id=? ORDER BY at DESC LIMIT ?)", me["id"], me["id"], SEARCHED_KEPT)
    return {"ok": True}


def recent_key(r):
    if r["product_id"]:
        return ("p", r["product_id"])
    return ("r", r["recipe_id"]) if r["recipe_id"] else ("e", r["planner_recipe_id"])


def planner_recent(r):
    """An Essensplaner recipe as its last entry here knows it: name, picture, values per portion."""
    basis = json.loads(r["basis"])
    return {"id": r["planner_recipe_id"], "planner": True, "name": r["name"], "brand": None, "image": r["image"],
            "estimated": False, "per_portion": products.values_of(basis, 100), "basis": basis}


def recent_items(me, rows):
    """The rows' items as the dialog lists them, in the rows' order, with the amount of each row's entry; items
    the person can't see (a recipe no longer shared) are left out."""
    found = {("p", p["id"]): product_out(p) for p in q(
        f"SELECT * FROM products WHERE id IN ({','.join('?' * len(rows))})", *(r["product_id"] for r in rows))}
    found |= {("r", r["id"]): r for r in visible_recipes(me, [r["recipe_id"] for r in rows if r["recipe_id"]])}
    found |= {("e", r["planner_recipe_id"]): planner_recent(r) for r in rows if r["planner_recipe_id"] is not None}
    return [found[key] | {"last_amount": r["amount"], "last_unit": r["unit"], "last_portion": r["portion"]}
            for r in rows if (key := recent_key(r)) in found]


# The latest entry of each item: SQLite takes the bare columns of a max() group from the row with the maximum.
LAST_ENTRIES = ("SELECT product_id, recipe_id, planner_recipe_id, name, image, basis, amount, unit, portion, "
                "max(day || ' ' || time) AS last FROM entries WHERE person_id=? AND slot{} AND deleted=0 "
                "AND (product_id IS NOT NULL OR recipe_id IS NOT NULL OR (planner_recipe_id IS NOT NULL AND basis IS NOT NULL)) "
                "GROUP BY product_id, recipe_id, planner_recipe_id ORDER BY last DESC")


@router.get("/api/recent")
def recent(me: Person, slot: Slot = "morning"):
    """entered: products, own recipes and the Essensplaner's recipes this person entered in this slot, most
    recent first, with the amount of the last entry ("+" adds it again); recipes have recipe=true, the
    Essensplaner's planner=true (from the last entry's copy, so without a call to it; decision 0075).
    others: the same for what was entered at the other meals, without what is in entered (decision 0095).
    searched: products last chosen from a search."""
    own = q(LAST_ENTRIES.format("=?") + " LIMIT ?", me["id"], slot, RECENT_SHOWN)
    shown = {recent_key(r) for r in own}
    # All of the other slots' items, so that leaving out the slot's own ones doesn't leave the section short.
    rest = [r for r in q(LAST_ENTRIES.format("<>?"), me["id"], slot) if recent_key(r) not in shown]
    others = []
    while rest and len(others) < OTHERS_SHOWN:  # again when a recipe no longer visible was left out
        take, rest = rest[:OTHERS_SHOWN - len(others)], rest[OTHERS_SHOWN - len(others):]
        others += recent_items(me, take)
    searched = q("SELECT p.* FROM searched s JOIN products p ON p.id=s.product_id WHERE s.person_id=? ORDER BY s.at DESC",
                 me["id"])
    return {"entered": recent_items(me, own), "others": others, "searched": [product_out(p) for p in searched]}
