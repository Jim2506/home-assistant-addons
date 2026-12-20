"""Favourites and recent items."""
from datetime import datetime

from fastapi import APIRouter

from app.catalog import get_product, product_out
from app.db import q, run, tx
from app.models import SearchedIn, Slot
from app.persons import Person
from app.recipes import visible_recipes

router = APIRouter()

SEARCHED_KEPT = 10
RECENT_SHOWN = 20


@router.get("/api/favorites")
def favorites(me: Person):
    return [product_out(p) | {"favorite": True} for p in q(
        "SELECT p.* FROM favorites f JOIN products p ON p.id=f.product_id WHERE f.person_id=? "
        "ORDER BY p.name COLLATE NOCASE", me["id"])]


@router.put("/api/favorites/{pid}")
def add_favorite(pid: int, me: Person):
    get_product(pid)
    q("INSERT OR IGNORE INTO favorites(person_id, product_id) VALUES(?,?)", me["id"], pid)
    return {"ok": True}


@router.delete("/api/favorites/{pid}")
def remove_favorite(pid: int, me: Person):
    q("DELETE FROM favorites WHERE person_id=? AND product_id=?", me["id"], pid)
    return {"ok": True}


@router.post("/api/searched")
def add_searched(b: SearchedIn, me: Person):
    """A product chosen from a search, for "Zuletzt gesucht"; only the last few are kept."""
    get_product(b.product_id)
    with tx() as c:
        run(c, "INSERT OR REPLACE INTO searched(person_id, product_id, at) VALUES(?,?,?)",
            me["id"], b.product_id, datetime.now().isoformat(timespec="milliseconds"))
        run(c, "DELETE FROM searched WHERE person_id=? AND product_id NOT IN "
               "(SELECT product_id FROM searched WHERE person_id=? ORDER BY at DESC LIMIT ?)", me["id"], me["id"], SEARCHED_KEPT)
    return {"ok": True}


@router.get("/api/recent")
def recent(me: Person, slot: Slot = "morning"):
    """entered: products and own recipes this person entered in this slot, most recent first, with the
    amount of the last entry ("+" adds it again); recipes have recipe=true. searched: products last
    chosen from a search."""
    # SQLite takes the bare columns of a max() group from the row with the maximum: the last entry.
    rows = q("SELECT product_id, recipe_id, amount, unit, portion, max(day || ' ' || time) AS last FROM entries "
             "WHERE person_id=? AND slot=? AND deleted=0 AND (product_id IS NOT NULL OR recipe_id IS NOT NULL) "
             "GROUP BY product_id, recipe_id ORDER BY last DESC LIMIT ?", me["id"], slot, RECENT_SHOWN)
    found = {("p", p["id"]): product_out(p) for p in q(
        f"SELECT * FROM products WHERE id IN ({','.join('?' * len(rows))})", *(r["product_id"] for r in rows))}
    found |= {("r", r["id"]): r for r in visible_recipes(me, [r["recipe_id"] for r in rows if r["recipe_id"]])}
    entered = [found[key] | {"last_amount": r["amount"], "last_unit": r["unit"], "last_portion": r["portion"]}
               for r in rows if (key := ("p", r["product_id"]) if r["product_id"] else ("r", r["recipe_id"])) in found]
    searched = q("SELECT p.* FROM searched s JOIN products p ON p.id=s.product_id WHERE s.person_id=? ORDER BY s.at DESC",
                 me["id"])
    return {"entered": entered, "searched": [product_out(p) for p in searched]}
