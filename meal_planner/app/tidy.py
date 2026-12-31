"""Older recipes with today's ingredient rules (decision 0068): the model tidies names, variants,
preparation and categories; amounts and units stay. One recipe in the editor as a proposal, or all
not yet tidied ones in the background, saved directly."""
import json
import logging
import sqlite3
import threading

from app import claude, db, importer, state
from app.db import q, run, tx
from app.names import name_key
from app.recipes import known_ingredient_names
from app.shopping import rebuild_list
from app.tracker_bridge import own_link_carried

FIELDS = ("name", "note", "prep", "category")


def propose(ingredients, known_names=None):
    """The ingredients as the model tidies them, and how many of them changed. Amount and unit are the
    stored ones; an ingredient the model left out stays as it was."""
    known = known_ingredient_names() if known_names is None else known_names
    return merged(ingredients, importer.tidy_ingredients(ingredients, known))


def merged(ingredients, answer):
    """(the ingredients with the model's answer per position, how many changed)."""
    out = [{**i, **a} if a else dict(i) for i, a in zip(ingredients, answer, strict=True)]
    changed = sum(any((o.get(k) or None) != (i.get(k) or None) for k in FIELDS) for i, o in zip(ingredients, out, strict=True))
    return out, changed


def renames(old, new):
    """{old name key: new name} for ingredients renamed in place: same position, amount and unit. Rows added
    or removed at the end are not renames. Only right when none was added or removed before the end (the bulk run)."""
    out = {}
    for a, b in zip(old, new, strict=False):
        if (a.get("amount"), a.get("unit")) != (b.get("amount"), b.get("unit")):
            continue
        if (ka := name_key(a.get("name"))) != name_key(b.get("name")) and ka:
            out[ka] = b["name"].strip()
    return out


def renamed(old, ingredients):
    """renames() for a recipe saved by hand (ingredients: IngredientIn), where rows are also added and removed
    (BUG-211): the editor sends the name each row had. Without it (an app from before that) by position, but not
    to a name the recipe already had. What belongs to a name stays with it while the recipe still has it."""
    before = {name_key(i.get("name")) for i in old}
    now = {name_key(i.name) for i in ingredients}
    if any("old_name" in i.model_fields_set for i in ingredients):
        pairs = {name_key(i.old_name): i.name for i in ingredients if name_key(i.old_name) in before}
    else:
        guessed = renames(old, [i.model_dump() for i in ingredients])
        pairs = {key: name for key, name in guessed.items() if name_key(name) not in before}
    return {key: name for key, name in pairs.items() if key and key not in now}


def carry_over(c, rid, names, links=True):
    """What belongs to an ingredient name goes with the new name of this recipe's ingredient: what is left
    off or thawed for this recipe on the list and in the plan; with links also the linked products (if the
    new name has none) and pantry staples (the old name stays there too, other recipes may still use it)."""
    for old_key, new in names.items() if links else ():
        new_key = name_key(new)
        for table in ("ingredient_products", "tracker_products"):
            linked = run(c, f"SELECT product_id FROM {table} WHERE key=?", old_key)
            if linked and not run(c, f"SELECT 1 FROM {table} WHERE key=?", new_key):
                run(c, f"INSERT INTO {table}(key,name,product_id) VALUES(?,?,?)", new_key, new, linked[0]["product_id"])
                if table == "ingredient_products":
                    own_link_carried(c, old_key, new_key)
        if run(c, "SELECT 1 FROM pantry WHERE key=?", old_key):
            run(c, "INSERT INTO pantry(key,name) VALUES(?,?) ON CONFLICT(key) DO NOTHING", new_key, new)
    if not names:
        return
    for r in run(c, "SELECT id, excluded FROM shopping_recipes WHERE recipe_id=? AND excluded IS NOT NULL", rid):
        keys = json.loads(r["excluded"])
        moved = list(dict.fromkeys(name_key(names[k]) if k in names else k for k in keys))
        if moved != keys:
            run(c, "UPDATE shopping_recipes SET excluded=? WHERE id=?", json.dumps(moved, ensure_ascii=False), r["id"])
    for r in run(c, "SELECT id, thaw FROM plan WHERE recipe_id=? AND thaw IS NOT NULL", rid):
        thaw = json.loads(r["thaw"])
        moved = []
        for n in (names.get(name_key(n), n) for n in thaw):
            if name_key(n) not in {name_key(m) for m in moved}:
                moved.append(n)
        if moved != thaw:
            run(c, "UPDATE plan SET thaw=? WHERE id=?", json.dumps(moved, ensure_ascii=False), r["id"])


def save(rid, ingredients):
    """Store a recipe's tidied ingredients (the bulk run); False when it is gone meanwhile."""
    with tx(immediate=True) as c:
        rows = run(c, "SELECT ingredients FROM recipes WHERE id=?", rid)
        if not rows:
            return False
        carry_over(c, rid, renames(json.loads(rows[0]["ingredients"]), ingredients))
        run(c, "UPDATE recipes SET ingredients=?, tidied=1 WHERE id=?", json.dumps(ingredients, ensure_ascii=False), rid)
        rebuild_list(c)
    if state.sensors:  # the bulk run and batch answers save outside a request (BUG-005)
        state.sensors.changed()
    return True


def backup_copy():
    """A copy of the database before the first bulk run changes recipes; the newest run's copy is kept."""
    src, dst = sqlite3.connect(db.DB), sqlite3.connect(f"{db.DB}.before-tidy.bak")
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()


class Tidier:
    """Tidies all recipes not tidied yet, one after the other, in a thread (like jobs.FactsFiller)."""
    STOP_AFTER = 3  # failures in a row (no API key, no credit): stop

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"running": False, "done": 0, "failed": 0, "changed": 0, "total": 0, "error": None}
        self.thread = None

    @staticmethod
    def pending():
        """Ids of recipes with ingredients that were not tidied yet, newest first."""
        return [r["id"] for r in q("SELECT id FROM recipes WHERE NOT tidied AND ingredients NOT IN ('', '[]') ORDER BY id DESC")]

    def status(self):
        batch = {"batch": state.batches.status("tidy"), "batch_result": state.batches.result("tidy")}
        with self.lock:
            if self.state["running"]:
                return {**self.state, "missing": self.state["total"] - self.state["done"], **batch}
        missing = len(self.pending())
        with self.lock:
            return {**self.state, "missing": missing, **batch}

    def start(self, batch=False):
        """Tidy now, one recipe after the other, or (batch) through the Batch API (decision 0069)."""
        with self.lock:
            if self.state["running"] or state.batches.status("tidy"):
                return
            ids = self.pending()
            if ids:
                backup_copy()
            if batch:
                return state.batches.start("tidy", ids)
            self.state = {"running": bool(ids), "done": 0, "failed": 0, "changed": 0, "total": len(ids), "error": None}
            if ids:
                self.thread = threading.Thread(target=self.run, args=(ids,), daemon=True)
                self.thread.start()

    def run(self, ids):
        in_a_row = 0
        known = known_ingredient_names()
        for rid in ids:
            try:
                rows = q("SELECT ingredients FROM recipes WHERE id=?", rid)
                if rows:
                    tidied, changed = propose(json.loads(rows[0]["ingredients"]), known)
                    if save(rid, tidied):
                        with self.lock:
                            self.state["changed"] += changed
                in_a_row = 0
                with self.lock:
                    self.state["done"] += 1
            except Exception as e:
                in_a_row += 1
                logging.getLogger("meal_planner.tidy").warning("tidying recipe %s failed: %s", rid, e)
                with self.lock:
                    self.state["failed"] += 1
                    self.state["error"] = claude.error_text(e, "meal_planner.tidy")
                if in_a_row >= self.STOP_AFTER:
                    break
        with self.lock:
            self.state["running"] = False

    def join(self):
        """Wait for the run (tests)."""
        if self.thread:
            self.thread.join(30)
