"""The weekly plan: entries in a range, planning, moving, copying and deleting them (meal prep and leftover
days, decision 0078), the freezer ingredients, the meals of a day for HA."""
import json
from datetime import date, timedelta

from fastapi import HTTPException

from app.db import q, run
from app.household import household, shares
from app.models import MEALS, unique_names
from app.names import name_key
from app.nutrition import known_values, with_nutrition
from app.recipes import parse_recipe
from app.shopping import LIST_RECIPE_COLUMNS, excluded_json, needs_more, pantry_names, rebuild_list, removed_recipes

# Within a day: Frühstück, Mittag, Abend, then entries without a slot.
MEAL_ORDER = "CASE p.meal " + " ".join(f"WHEN '{m}' THEN {n}" for n, m in enumerate(MEALS)) + f" ELSE {len(MEALS)} END"

RECENT_DAYS = 14
NEVER_COOKED_DAYS = 60  # a never cooked recipe ranks like one cooked two months ago

THAW_CATEGORIES = {"frozen": "Tiefkühl", "meat_fish": "Fleisch & Fisch"}
GERMAN_DAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")


def plan_rows(start, days):
    """Plan entries in range; list_id is the shopping_recipes id if the entry is on the list.
    leftover_of/leftover_day: the entry eats the leftovers of that (cook day) entry; leftover_list_id: the cook
    day's list_id, whatever week it is in.
    recipe_id NULL: an entry without recipe, title is its own text (decision 0035).
    eats: the portions eaten that day: a cook day's servings without what its leftover days get (decision 0078)."""
    end = start + timedelta(days=days)
    return q(
        "SELECT p.id,p.day,p.servings,p.recipe_id,p.meal,p.leftover_of,lp.day leftover_day,"
        "p.servings-coalesce((SELECT SUM(l.servings) FROM plan l WHERE l.leftover_of=p.id),0) eats,"
        "coalesce(r.title,p.title) title,r.thumbnail,s.id list_id,ls.id leftover_list_id,p.thaw "
        "FROM plan p LEFT JOIN recipes r ON r.id=p.recipe_id LEFT JOIN shopping_recipes s ON s.plan_id=p.id "
        "LEFT JOIN plan lp ON lp.id=p.leftover_of LEFT JOIN shopping_recipes ls ON ls.plan_id=p.leftover_of "
        "WHERE p.day>=? AND p.day<? AND (p.recipe_id IS NULL OR r.id IS NOT NULL) "
        "ORDER BY p.day, " + MEAL_ORDER + ", p.id",
        start.isoformat(), end.isoformat(),
    )


def plan_entries(start, days):
    """Plan entries in range (see plan_rows); thaw: names of ingredients in the freezer (decision 0036)."""
    rows = plan_rows(start, days)
    for r in rows:
        r["thaw"] = json.loads(r["thaw"] or "[]")
    return rows


def with_kcal(entries):
    """kcal of one portion of each entry's recipe, for the day total (decision 0066); None if unknown."""
    ids = sorted({e["recipe_id"] for e in entries if e["recipe_id"]})
    kcal = {}
    if ids:
        known = known_values()
        for r in q(f"SELECT * FROM recipes WHERE id IN ({','.join('?' * len(ids))})", *ids):
            values = with_nutrition(parse_recipe(r), known)["nutrition"] or {}
            kcal[r["id"]] = values.get("kcal")
    for e in entries:
        e["kcal"] = kcal.get(e["recipe_id"])
    return entries


def insert_plan(c, day, recipe_id, servings, leftover_of=None, meal=None, title=None):
    return run(c, "INSERT INTO plan(day,recipe_id,servings,leftover_of,meal,title) VALUES(?,?,?,?,?,?)",
               day.isoformat() if isinstance(day, date) else day, recipe_id, servings, leftover_of, meal, title)


NO_COOK_DAY = "Kochtag für die Reste nicht gefunden"


def check_cook_day(c, cook_id, recipe_id, day):
    """A day can eat the leftovers of cook_id: a cook day (no leftover itself) of the same recipe, on or before day."""
    cook = run(c, "SELECT day FROM plan WHERE id=? AND leftover_of IS NULL AND recipe_id IS ?", cook_id, recipe_id)
    if recipe_id is None or not cook:
        raise HTTPException(400, NO_COOK_DAY)
    if day < cook[0]["day"]:
        raise HTTPException(409, LEFTOVER_BEFORE_COOK)


def plan_recipe(c, days, recipe_id, servings, meal=None, meal_prep=False, leftover_of=None):
    """Plans a recipe on the days (sorted), servings each. With meal_prep, servings are cooked once on the first
    day; the household eats from them, and the other days are leftover entries with what is left (not shopped
    for; decision 0078). A day with nothing left is refused. leftover_of: one day eating that cook day's
    leftovers. → the new ids."""
    if leftover_of is not None:
        if len(days) > 1:
            raise HTTPException(400, NO_COOK_DAY)
        check_cook_day(c, leftover_of, recipe_id, days[0].isoformat())
        return [insert_plan(c, days[0], recipe_id, servings, leftover_of, meal)]
    if not meal_prep or len(days) == 1:
        return [insert_plan(c, d, recipe_id, servings, meal=meal) for d in days]
    split = shares(servings, len(days), household(c))
    if (empty := next((d for d, n in zip(days, split, strict=True) if not n), None)) is not None:
        raise HTTPException(400, f"Für {GERMAN_DAYS[empty.weekday()]} bleibt nichts übrig: mehr Portionen kochen "
                                 "oder weniger Tage wählen.")
    cook = insert_plan(c, days[0], recipe_id, servings, meal=meal)
    return [cook] + [insert_plan(c, d, recipe_id, n, cook, meal) for d, n in zip(days[1:], split[1:], strict=True)]


def copy_days(c, source, days, shift):
    """Copies the plan of [source, source+days) by shift; meal prep links are kept within the range → the new ids."""
    rows = run(c, "SELECT id,day,recipe_id,servings,leftover_of,meal,title FROM plan WHERE day>=? AND day<? ORDER BY day,id",
               source.isoformat(), (source + timedelta(days=days)).isoformat())
    new_ids = {}
    for r in rows:  # cook days come before their leftovers
        new_ids[r["id"]] = insert_plan(c, date.fromisoformat(r["day"]) + shift, r["recipe_id"], r["servings"],
                                       new_ids.get(r["leftover_of"]), r["meal"], r["title"])
    return list(new_ids.values())


LEFTOVER_BEFORE_COOK = "Reste können nicht vor ihrem Kochtag liegen."
COOK_AFTER_LEFTOVERS = "Der Kochtag kann nicht nach seinen Resten liegen. Zuerst die Reste-Tage verschieben."


def change_entry(c, pid, b):
    """Moves an entry to another day, changes its servings, slot or freezer ingredients, or the text of an entry
    without recipe (b: models.PlanMoveIn). The list keeps its own servings. Leftovers stay on or after their
    cook day (review BE-7). leftover_of links a meal to a cook day again (undo of removing the cook day, BUG-004)."""
    if not (row := run(c, "SELECT recipe_id,thaw,leftover_of,day FROM plan WHERE id=?", pid)):
        raise HTTPException(404, "Planeintrag nicht gefunden")
    if b.day and (day := b.day.isoformat()) != row[0]["day"]:  # the edit sheet sends the day it has: only a move counts
        if row[0]["leftover_of"] and run(c, "SELECT 1 FROM plan WHERE id=? AND day>?", row[0]["leftover_of"], day):
            raise HTTPException(409, LEFTOVER_BEFORE_COOK)
        if run(c, "SELECT 1 FROM plan WHERE leftover_of=? AND day<?", pid, day):
            raise HTTPException(409, COOK_AFTER_LEFTOVERS)
    if b.leftover_of is not None:  # an ordinary meal links to a cook day again: on or after it, not itself one
        if b.leftover_of == pid or run(c, "SELECT 1 FROM plan WHERE leftover_of=?", pid):
            raise HTTPException(400, NO_COOK_DAY)
        check_cook_day(c, b.leftover_of, row[0]["recipe_id"], b.day.isoformat() if b.day else row[0]["day"])
        run(c, "UPDATE plan SET leftover_of=? WHERE id=?", b.leftover_of, pid)
        if run(c, "SELECT 1 FROM shopping_recipes WHERE plan_id=?", pid):  # leftovers aren't bought (decision 0078)
            run(c, "DELETE FROM shopping_recipes WHERE plan_id=?", pid)
            rebuild_list(c)
    if b.thaw is not None and row[0]["recipe_id"] is not None:
        set_thaw(c, pid, unique_names(b.thaw), json.loads(row[0]["thaw"] or "[]"))
    if b.title and row[0]["recipe_id"] is None:
        run(c, "UPDATE plan SET title=? WHERE id=?", b.title, pid)
    if b.day:
        run(c, "UPDATE plan SET day=? WHERE id=?", b.day.isoformat(), pid)
    if b.servings and row[0]["recipe_id"] is not None:
        run(c, "UPDATE plan SET servings=? WHERE id=?", b.servings, pid)
    if b.meal is not None:
        run(c, "UPDATE plan SET meal=? WHERE id=?", b.meal or None, pid)


def cook_more(c, pid, servings):
    """"N Portionen fehlen" (decision 0078): cook more on the entry's cook day. A leftover day gets them too;
    a cook day on the shopping list buys for them."""
    if not (row := run(c, "SELECT recipe_id,leftover_of FROM plan WHERE id=?", pid)) or row[0]["recipe_id"] is None:
        raise HTTPException(404, "Planeintrag nicht gefunden")
    cook = row[0]["leftover_of"] or pid
    run(c, "UPDATE plan SET servings=min(100,servings+?) WHERE id IN (?,?)", servings, cook, pid)
    if run(c, "SELECT id FROM shopping_recipes WHERE plan_id=?", cook):
        run(c, "UPDATE shopping_recipes SET servings=min(100,servings+?) WHERE plan_id=?", servings, cook)
        rebuild_list(c)


def delete_entry(c, pid):
    """Deletes an entry; leftover entries of a deleted cook day become ordinary meals. → what the undo needs: their
    ids; the list recipe of the entry with the list's own servings and left-off ingredients, if it had one; and the
    ticked or hidden items that are gone with it, or of which less is needed now (the undo needs more again, which
    alone would untick them)."""
    leftovers = [r["id"] for r in run(c, "SELECT id FROM plan WHERE leftover_of=? ORDER BY id", pid)]
    listed = run(c, f"SELECT {LIST_RECIPE_COLUMNS} FROM shopping_recipes WHERE plan_id=?", pid)
    items = run(c, "SELECT name,unit,amount,checked,cleared FROM shopping WHERE manual=0 AND (checked=1 OR cleared=1)")
    run(c, "DELETE FROM shopping_recipes WHERE plan_id=?", pid)
    run(c, "DELETE FROM plan WHERE id=?", pid)
    run(c, "UPDATE plan SET leftover_of=NULL WHERE leftover_of=?", pid)
    rebuild_list(c)
    left = {(name_key(r["name"]), r["unit"]): r["amount"] for r in run(c, "SELECT name,unit,amount FROM shopping WHERE manual=0")}
    lost = [{**{k: i[k] for k in ("name", "unit", "checked", "cleared")}, "if_gone": True} for i in items
            if (key := (name_key(i["name"]), i["unit"])) not in left or needs_more(left[key], i["amount"])]
    return leftovers, removed_recipes(listed), lost


def set_thaw(c, pid, names, old):
    """Store the freezer ingredients of a plan entry. On the shopping list they are left off (they are at
    home); unmarked ones come back unless they are pantry staples."""
    run(c, "UPDATE plan SET thaw=? WHERE id=?", json.dumps(names, ensure_ascii=False) if names else None, pid)
    listed = run(c, "SELECT id,recipe_id,excluded FROM shopping_recipes WHERE plan_id=?", pid)
    if not listed:
        return
    keys, staples = {name_key(n) for n in names}, pantry_names(c)
    unmarked = {name_key(n) for n in old} - keys - set(staples)
    excluded = [k for k in json.loads(listed[0]["excluded"] or "[]") if k not in unmarked] + sorted(keys)
    run(c, "UPDATE shopping_recipes SET excluded=? WHERE id=?", excluded_json(c, None, excluded), listed[0]["id"])
    rebuild_list(c)


def plan_of_day(day):
    """The meals of one day for the HA sensors; frozen / meat_fish: what may need thawing (not for leftovers)."""
    meals, entries = [], plan_entries(day, 1)
    ids = sorted({r["recipe_id"] for r in entries if r["recipe_id"] and not r["leftover_of"]})
    # The ingredients straight from the table, in one query: no nutrition needed here (review MP-6).
    stored = {r["id"]: json.loads(r["ingredients"] or "[]") for r in
              q(f"SELECT id, ingredients FROM recipes WHERE id IN ({','.join('?' * len(ids))})", *ids)} if ids else {}
    for r in entries:
        leftover = bool(r["leftover_of"])
        ings = [] if leftover or not r["recipe_id"] else stored.get(r["recipe_id"], [])
        meals.append({"title": r["title"], "meal": r["meal"], "servings": r["servings"], "leftover": leftover,
                      **{key: [i["name"] for i in ings if i.get("category") == cat] for key, cat in THAW_CATEGORIES.items()},
                      "thaw": [] if leftover else r["thaw"]})
    return meals
