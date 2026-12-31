"""Shopping list rules and the pantry staples.

The list is driven by shopping_recipes; see .docs/decisions/0007-per-recipe-shopping-list.md.
"""
import json

from fastapi import HTTPException

from app import importer
from app.db import q, run, tx
from app.names import name_key

TO_BASE = {"kg": ("g", 1000), "l": ("ml", 1000)}
CAT_ORDER = {c: n for n, c in enumerate(importer.CATEGORIES)}

FREQUENT_MIN = 2  # added at least this often to count as a regular item
FREQUENT_LIMIT = 8
KEEP_CHANGES = 1000  # ids of applied changes remembered: weeks of shopping, for a phone that opens the app again late

LIST_RECIPE_COLUMNS = "plan_id,recipe_id,servings,excluded"
ITEM_COLUMNS = "name,amount,unit,category,category_pending,note,to_taste,checked,manual,cleared"


def once(c, change_id, apply):
    """apply()'s answer (JSON). A change of the app's queue whose id was applied before isn't applied again and gets its
    first answer: the app sends one again when it hasn't seen the answer (decision 0103). c: an immediate tx(), so the
    same change twice at once waits here, and the id is kept only together with the change."""
    if change_id is None:
        return apply()
    if before := run(c, "SELECT answer FROM applied_changes WHERE id=?", change_id):
        return json.loads(before[0]["answer"])
    answer = apply()
    seq = run(c, "INSERT INTO applied_changes(id, answer) VALUES(?,?)", change_id, json.dumps(answer))
    run(c, "DELETE FROM applied_changes WHERE seq<=?", seq - KEEP_CHANGES)
    return answer


def aggregate(entries):
    """Sum ingredients over entries {ps: wanted servings, rs: recipe servings, ingredients, excluded};
    kg/l become g/ml. Keyed by (lowercased name, unit). Notes ("light", "Bio") are collected
    without duplicates, so variants moved to the note stay visible on the list. to_taste: an amount
    plus at least one "n.B." in the same unit, so the hint isn't swallowed by the sum."""
    agg = {}
    for p in entries:
        f = (p["ps"] or p["rs"] or 1) / (p["rs"] or 1)
        excluded = set(json.loads(p.get("excluded") or "[]"))
        for i in json.loads(p["ingredients"]):
            if name_key(i["name"]) in excluded:  # unticked in the check dialog / pantry
                continue
            amt, unit = i.get("amount"), i.get("unit")
            if amt is not None and unit in TO_BASE:
                unit, m = TO_BASE[unit]
                amt *= m
            e = agg.setdefault(
                (name_key(i["name"]), unit),
                {"name": i["name"].strip(), "amount": None, "unit": unit,
                 "category": i.get("category") or "Sonstiges", "note": None, "to_taste": False},
            )
            if amt is not None:
                e["amount"] = round((e["amount"] or 0) + amt * f, 1)
            else:
                e["to_taste"] = True
            note = (i.get("note") or "").strip()
            if note and name_key(note) not in [name_key(n) for n in (e["note"] or "").split(", ") if n]:
                e["note"] = f'{e["note"]}, {note}' if e["note"] else note
    for e in agg.values():
        e["to_taste"] = e["to_taste"] and e["amount"] is not None  # only "n.B." anyway: nothing to add
    return agg


def needs_more(old_amount, new_amount):
    """True if the list now asks for more than when the item was checked."""
    if new_amount is None:
        return False
    return old_amount is None or new_amount > old_amount + 1e-9


def rebuild_list(c):
    """Recompute derived items from shopping_recipes. Manual items are untouched.

    Checked/cleared state carries over per (name, unit), unless the required amount
    grew (a newly added recipe needs more than what was already bought).
    """
    entries = run(
        c,
        "SELECT s.servings ps, r.servings rs, r.ingredients, s.excluded FROM shopping_recipes s "
        "JOIN recipes r ON r.id=s.recipe_id",
    )
    agg = aggregate(entries)
    old = {(name_key(r["name"]), r["unit"]): r
           for r in run(c, "SELECT name,unit,amount,checked,cleared FROM shopping WHERE manual=0")}
    run(c, "DELETE FROM shopping WHERE manual=0")
    for k, e in agg.items():
        o = old.get(k)
        keep = o is not None and not needs_more(o["amount"], e["amount"])
        run(c, "INSERT INTO shopping(name,amount,unit,category,note,to_taste,checked,cleared) VALUES(?,?,?,?,?,?,?,?)",
            e["name"], e["amount"], e["unit"], e["category"], e["note"], int(e["to_taste"]),
            o["checked"] if keep else 0, o["cleared"] if keep else 0)


def pantry_names(c):
    """Pantry staples: casefolded name -> name."""
    return {r["key"]: r["name"] for r in run(c, "SELECT key,name FROM pantry")}


def pantry_list():
    """Pantry staples (decision 0027), sorted: unticked by default when a recipe goes on the list."""
    with tx() as c:
        return sorted(pantry_names(c).values(), key=str.casefold)


def excluded_json(c, recipe_id, names, thaw=None):
    """Stored form of the left-off ingredients: given names, or (None) the recipe's pantry staples plus the
    ingredients in the freezer for this plan entry (thaw: JSON list of names, decision 0036)."""
    if names is None:
        staples = pantry_names(c)
        ings = json.loads(run(c, "SELECT ingredients FROM recipes WHERE id=?", recipe_id)[0]["ingredients"])
        keys = [name_key(i["name"]) for i in ings if name_key(i["name"]) in staples]
        keys += [name_key(n) for n in json.loads(thaw or "[]")]
    else:
        keys = [name_key(n) for n in names]
    keys = list(dict.fromkeys(keys))
    return json.dumps(keys, ensure_ascii=False) if keys else None


def removed_recipes(rows):
    """shopping_recipes rows as POST /api/shopping/restore takes them back."""
    return [{**r, "excluded": json.loads(r["excluded"] or "[]")} for r in rows]


def restored_category(i):
    """(category, category_pending) of an item by hand that comes back (RestoreItemIn). One that was waiting takes
    the category known for its name by now, else it goes on waiting, unless there is no model to ask (BUG-168)."""
    from app import categories, claude
    category = i.category if i.category in importer.CATEGORIES else "Sonstiges"
    if not i.category_pending:
        return category, None
    if known := categories.known().get(name_key(i.name)):
        return known, None
    return category, i.category_pending.isoformat(timespec="seconds") if claude.available() else None


def restore_state(c, recipes, items):
    """Bring back list recipes (RestoreRecipeIn) not on the list again, whose plan entry and recipe still
    exist; manual items (RestoreItemIn) not on the list; the checked state of derived items. Used by undo
    (decision 0048) and by the backup file (decision 0065). Returns the number of recipes added."""
    now = {(name_key(r["name"]), r["unit"]): (r["checked"], r["cleared"])
           for r in run(c, "SELECT name,unit,checked,cleared FROM shopping WHERE manual=0")}
    added = 0
    for r in recipes:
        if not run(c, "SELECT 1 FROM recipes WHERE id=?", r.recipe_id):
            continue
        if r.plan_id is not None and (not run(c, "SELECT 1 FROM plan WHERE id=?", r.plan_id)
                                      or run(c, "SELECT 1 FROM shopping_recipes WHERE plan_id=?", r.plan_id)):
            continue
        run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(?,?,?,?)",
            r.plan_id, r.recipe_id, r.servings, excluded_json(c, r.recipe_id, r.excluded))
        added += 1
    if added:
        rebuild_list(c)
    for i in items:
        if i.manual:
            if not run(c, "SELECT 1 FROM shopping WHERE manual=1 AND name=? COLLATE NOCASE AND unit IS ?", i.name, i.unit):
                run(c, "INSERT INTO shopping(name,amount,unit,category,category_pending,note,to_taste,checked,manual) "
                       "VALUES(?,?,?,?,?,?,?,?,1)",
                    i.name, i.amount, i.unit, *restored_category(i), i.note, int(i.to_taste), int(i.checked))
        else:
            kept = now.get((name_key(i.name), i.unit)) if i.if_gone else None  # someone may have changed it since
            run(c, "UPDATE shopping SET checked=?, cleared=? WHERE manual=0 AND name=? COLLATE NOCASE AND unit IS ?",
                *(kept or (int(i.checked), int(i.cleared))), i.name, i.unit)
    return added


def add_manual(c, name, category):
    """An item added by hand (in the app or in HA). category: the one known for its name; None: it waits and is
    sorted in with the others a little later (categories.sort_in_list, decision 0077), unless there is no
    model to ask."""
    from app import categories, claude
    pending = None if category or not claude.available() else categories.now_text()
    item = run(c, "INSERT INTO shopping(name,category,manual,category_pending) VALUES(?,?,1,?)",
               name, category or "Sonstiges", pending)
    remember_manual(c, name)
    return item


def remember_manual(c, name):
    """Count an item added by hand, for the "Häufig" suggestions."""
    run(c, "INSERT INTO manual_history(key,name,count) VALUES(?,?,1) "
           "ON CONFLICT(key) DO UPDATE SET count=count+1, name=excluded.name", name_key(name), name)


# --- The list as the routes show and change it -------------------------------------------------

def list_view(c):
    """Recipes on the list plus visible items (categories in store-walk order, not alphabetical).
    pantry: pantry staples the list recipes need but that were left off, as a reminder to check them.
    frequent: items often added by hand that aren't on the list (decision 0030)."""
    from app.nutrition import linked_products, product_label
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


def list_plan_entry(c, plan_id, servings=None, excluded=None):
    """Puts a plan entry's recipe on the list (once; a second time answers the first) → the list recipe's id."""
    p = run(c, "SELECT id,recipe_id,servings,leftover_of,thaw FROM plan WHERE id=?", plan_id)
    if not p:
        raise HTTPException(404, "Planeintrag nicht gefunden")
    if p[0]["leftover_of"]:
        raise HTTPException(400, "Reste werden nicht eingekauft: das Rezept steht am Kochtag auf der Liste")
    if p[0]["recipe_id"] is None:
        raise HTTPException(400, "Ein Eintrag ohne Rezept hat nichts zum Einkaufen")
    if existing := run(c, "SELECT id FROM shopping_recipes WHERE plan_id=?", plan_id):
        return existing[0]["id"]
    lid = run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(?,?,?,?)",
              p[0]["id"], p[0]["recipe_id"], servings or p[0]["servings"],
              excluded_json(c, p[0]["recipe_id"], excluded, p[0]["thaw"]))
    rebuild_list(c)
    return lid


def list_recipe(c, recipe_id, servings=None, excluded=None):
    """Puts a recipe on the list without plan entry (servings: default the household's or the recipe's) → its id."""
    from app.household import default_servings
    r = run(c, "SELECT servings FROM recipes WHERE id=?", recipe_id)
    if not r:
        raise HTTPException(404, "Rezept nicht gefunden")
    lid = run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(NULL,?,?,?)",
              recipe_id, servings or default_servings(r[0]["servings"]), excluded_json(c, recipe_id, excluded))
    rebuild_list(c)
    return lid


def list_range(c, start, end):
    """Puts all plan entries in [start, end) on the list that aren't on it yet, without their pantry staples.
    Leftover entries are skipped: their cook day buys for them. → the new list recipes' ids."""
    entries = run(c, "SELECT p.id,p.recipe_id,p.servings,p.thaw FROM plan p WHERE p.day>=? AND p.day<? "
                     "AND p.recipe_id IS NOT NULL AND p.leftover_of IS NULL "
                     "AND NOT EXISTS (SELECT 1 FROM shopping_recipes s WHERE s.plan_id=p.id)",
                  start.isoformat(), end.isoformat())
    ids = [run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(?,?,?,?)",
               p["id"], p["recipe_id"], p["servings"], excluded_json(c, p["recipe_id"], None, p["thaw"]))
           for p in entries]
    rebuild_list(c)
    return ids


def change_list_recipe(c, lid, servings=None, excluded=None):
    """Servings to buy and/or left-off ingredients for one recipe on the list; the plan entry keeps its own servings."""
    row = run(c, "SELECT id,recipe_id FROM shopping_recipes WHERE id=?", lid)
    if not row:
        raise HTTPException(404, "Rezept ist nicht auf der Einkaufsliste")
    if servings:
        run(c, "UPDATE shopping_recipes SET servings=? WHERE id=?", servings, lid)
    if excluded is not None:
        run(c, "UPDATE shopping_recipes SET excluded=? WHERE id=?", excluded_json(c, row[0]["recipe_id"], excluded), lid)
    rebuild_list(c)


def set_pantry(c, name, have):
    if have:
        run(c, "INSERT OR REPLACE INTO pantry(key,name) VALUES(?,?)", name_key(name), name)
    else:
        run(c, "DELETE FROM pantry WHERE key=?", name_key(name))


def remove_list_recipe(c, lid):
    """Takes a recipe off the list → the removed recipe and the state of the derived items, for undo (restore)."""
    gone = run(c, f"SELECT {LIST_RECIPE_COLUMNS} FROM shopping_recipes WHERE id=?", lid)
    items = run(c, f"SELECT {ITEM_COLUMNS} FROM shopping WHERE manual=0 AND (checked=1 OR cleared=1)")
    run(c, "DELETE FROM shopping_recipes WHERE id=?", lid)
    rebuild_list(c)
    return {"recipes": removed_recipes(gone), "items": items}


def edit_item(c, name, category=None, quantity=None):
    """Changes an item of the list, all its units (decision 0077). A category goes for the name everywhere (the
    list, the recipes, what is learned). quantity (amount, unit) makes the item one added by hand with that
    quantity; what the recipes ask for is hidden like a cleared item and comes back only if they ask for more later."""
    from app import categories
    key = name_key(name)
    rows = [r for r in run(c, "SELECT id,name,amount,unit,category,note,checked,manual,category_pending "
                              "FROM shopping WHERE cleared=0")
            if name_key(r["name"]) == key]
    if not rows:
        raise HTTPException(404, "Artikel ist nicht auf der Einkaufsliste")
    lead = next((r for r in rows if not r["manual"]), rows[0])
    if category:
        categories.set_category(c, lead["name"], category)
    if quantity is not None:
        notes = ", ".join(dict.fromkeys(n for r in rows for n in (r["note"] or "").split(", ") if n)) or None
        for r in rows:
            if r["manual"]:
                run(c, "DELETE FROM shopping WHERE id=?", r["id"])
            else:
                run(c, "UPDATE shopping SET cleared=1 WHERE id=?", r["id"])
        # still waiting to be sorted in unless a category was chosen; the earliest wait keeps it short
        pending = None if category else min((r["category_pending"] for r in rows if r["category_pending"]), default=None)
        run(c, "INSERT INTO shopping(name,amount,unit,category,note,checked,manual,category_pending) "
               "VALUES(?,?,?,?,?,?,1,?)",
            lead["name"], *quantity, category or lead["category"], notes, int(all(r["checked"] for r in rows)), pending)


def clear_checked(c, keys=None):
    """Manual checked items are deleted; derived ones are hidden (see rebuild_list). keys: only these, as
    (name, unit); name compared by name_key, exact unit."""
    checked = run(c, "SELECT id,name,unit FROM shopping WHERE checked=1")
    if keys is not None:
        wanted = {(name_key(name), unit or None) for name, unit in keys}
        checked = [r for r in checked if (name_key(r["name"]), r["unit"]) in wanted]
    ids = [(r["id"],) for r in checked]
    c.executemany("DELETE FROM shopping WHERE id=? AND manual=1", ids)
    c.executemany("UPDATE shopping SET cleared=1 WHERE id=? AND manual=0", ids)


def clear_all(c):
    """Empties the whole list: recipes and all items → what was removed, for undo (restore)."""
    recipes = run(c, f"SELECT {LIST_RECIPE_COLUMNS} FROM shopping_recipes ORDER BY id")
    items = run(c, f"SELECT {ITEM_COLUMNS} FROM shopping")
    run(c, "DELETE FROM shopping_recipes")
    run(c, "DELETE FROM shopping")
    return {"recipes": removed_recipes(recipes), "items": items}


def check_by_key(c, name, unit, checked):
    """Case-insensitive name match, exact unit match → how many items changed (none is fine)."""
    key = name_key(name)
    ids = [r["id"] for r in run(c, "SELECT id,name FROM shopping WHERE unit IS ?", unit or None) if name_key(r["name"]) == key]
    c.executemany("UPDATE shopping SET checked=? WHERE id=?", [(int(checked), i) for i in ids])
    return len(ids)


def merge_left_off(c, keys, target_key, target):
    """After a merge, what was left off or marked under a merged name applies to the target (decision 0045):
    pantry staples, ingredients unticked for a recipe on the list, ingredients in the freezer for a plan entry."""
    if not keys:
        return
    marks = ",".join("?" * len(keys))
    if run(c, f"SELECT 1 FROM pantry WHERE key IN ({marks})", *keys):
        run(c, f"DELETE FROM pantry WHERE key IN ({marks})", *keys)
        run(c, "INSERT INTO pantry(key,name) VALUES(?,?) ON CONFLICT(key) DO NOTHING", target_key, target)

    def renamed(names, key_of, to):
        out = [to if key_of(n) in keys else n for n in names]
        return list(dict.fromkeys(out)) if out != names else None  # None: nothing to change

    for r in run(c, "SELECT id, excluded FROM shopping_recipes WHERE excluded IS NOT NULL"):
        if (new := renamed(json.loads(r["excluded"]), lambda k: k, target_key)) is not None:
            run(c, "UPDATE shopping_recipes SET excluded=? WHERE id=?", json.dumps(new, ensure_ascii=False), r["id"])
    for r in run(c, "SELECT id, thaw FROM plan WHERE thaw IS NOT NULL"):
        names = json.loads(r["thaw"])
        new = renamed(names, str.casefold, target)
        if new is not None:  # the target may already be there in another spelling
            new = [n for i, n in enumerate(new) if name_key(n) not in {name_key(m) for m in new[:i]}]
            run(c, "UPDATE plan SET thaw=? WHERE id=?", json.dumps(new, ensure_ascii=False), r["id"])


class TodoStore:
    """The shopping list as todo_sync.TodoSync sees it. Names are compared lowercased in Python:
    SQLite's lower() only knows ASCII ("Äpfel")."""

    @staticmethod
    def read():
        return q("SELECT name,amount,unit,category,note,to_taste,checked,manual FROM shopping WHERE cleared=0")

    @staticmethod
    def check(lname, checked):
        with tx() as c:
            for r in run(c, "SELECT id,name FROM shopping WHERE cleared=0"):
                if name_key(r["name"]) == lname:
                    run(c, "UPDATE shopping SET checked=? WHERE id=?", int(checked), r["id"])

    @staticmethod
    def add(name):
        """Manual item from HA; skipped if the name is already on the list (a retried sync)."""
        from app import categories
        category = categories.known().get(name_key(name))
        with tx(immediate=True) as c:
            if any(name_key(r["name"]) == name_key(name) for r in run(c, "SELECT name FROM shopping WHERE cleared=0")):
                return
            add_manual(c, name.strip(), category)

    @staticmethod
    def last():
        return {r["name"]: bool(r["checked"]) for r in q("SELECT name,checked FROM todo_sync")}

    @staticmethod
    def save_last(mapping):
        with tx() as c:
            run(c, "DELETE FROM todo_sync")
            for name, checked in mapping.items():
                run(c, "INSERT INTO todo_sync(name,checked) VALUES(?,?)", name, int(checked))
