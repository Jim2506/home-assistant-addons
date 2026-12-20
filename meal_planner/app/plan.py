"""The weekly plan: entries in a range, the freezer ingredients, the meals of a day for HA."""
import json
from datetime import date, timedelta

from app.db import q, run
from app.models import MEALS
from app.recipes import get_recipe
from app.shopping import excluded_json, pantry_names, rebuild_list

# Within a day: Frühstück, Mittag, Abend, then entries without a slot.
MEAL_ORDER = "CASE p.meal " + " ".join(f"WHEN '{m}' THEN {n}" for n, m in enumerate(MEALS)) + f" ELSE {len(MEALS)} END"

RECENT_DAYS = 14
NEVER_COOKED_DAYS = 60  # a never cooked recipe ranks like one cooked two months ago

THAW_CATEGORIES = {"frozen": "Tiefkühl", "meat_fish": "Fleisch & Fisch"}


def plan_rows(start, days):
    """Plan entries in range; list_id is the shopping_recipes id if the entry is on the list.
    leftover_of/leftover_day: the entry eats the leftovers of that (cook day) entry.
    recipe_id NULL: an entry without recipe, title is its own text (decision 0035)."""
    end = start + timedelta(days=days)
    return q(
        "SELECT p.id,p.day,p.servings,p.recipe_id,p.meal,p.leftover_of,lp.day leftover_day,"
        "coalesce(r.title,p.title) title,r.thumbnail,s.id list_id,p.thaw "
        "FROM plan p LEFT JOIN recipes r ON r.id=p.recipe_id LEFT JOIN shopping_recipes s ON s.plan_id=p.id "
        "LEFT JOIN plan lp ON lp.id=p.leftover_of "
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


def insert_plan(c, day, recipe_id, servings, leftover_of=None, meal=None, title=None):
    return run(c, "INSERT INTO plan(day,recipe_id,servings,leftover_of,meal,title) VALUES(?,?,?,?,?,?)",
               day.isoformat() if isinstance(day, date) else day, recipe_id, servings, leftover_of, meal, title)


def set_thaw(c, pid, names, old):
    """Store the freezer ingredients of a plan entry. On the shopping list they are left off (they are at
    home); unmarked ones come back unless they are pantry staples."""
    run(c, "UPDATE plan SET thaw=? WHERE id=?", json.dumps(names, ensure_ascii=False) if names else None, pid)
    listed = run(c, "SELECT id,recipe_id,excluded FROM shopping_recipes WHERE plan_id=?", pid)
    if not listed:
        return
    keys, staples = {n.casefold() for n in names}, pantry_names(c)
    unmarked = {n.casefold() for n in old} - keys - set(staples)
    excluded = [k for k in json.loads(listed[0]["excluded"] or "[]") if k not in unmarked] + sorted(keys)
    run(c, "UPDATE shopping_recipes SET excluded=? WHERE id=?", excluded_json(c, None, excluded), listed[0]["id"])
    rebuild_list(c)


def plan_of_day(day):
    """The meals of one day for the HA sensors; frozen / meat_fish: what may need thawing (not for leftovers)."""
    meals = []
    for r in plan_entries(day, 1):
        leftover = bool(r["leftover_of"])
        ings = [] if leftover or not r["recipe_id"] else get_recipe(r["recipe_id"])["ingredients"]
        meals.append({"title": r["title"], "meal": r["meal"], "servings": r["servings"], "leftover": leftover,
                      **{key: [i["name"] for i in ings if i.get("category") == cat] for key, cat in THAW_CATEGORIES.items()},
                      "thaw": [] if leftover else r["thaw"]})
    return meals
