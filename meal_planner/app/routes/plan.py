"""The weekly plan."""
import json
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app import ideas
from app.db import q, run, tx
from app.household import default_servings, household, set_household, shares
from app.models import HouseholdIn, PlanCopyIn, PlanFillIn, PlanIn, PlanMoreIn, PlanMoveIn, PlanSwapIn, unique_names
from app.nutrition import known_values, with_nutrition
from app.plan import insert_plan, plan_entries, set_thaw
from app.recipes import parse_recipe
from app.shopping import rebuild_list

router = APIRouter()
GERMAN_DAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")


@router.get("/api/plan")
def get_plan(start: date, days: Annotated[int, Query(ge=1, le=62)] = 7):
    """Plan entries in range (see plan_rows); thaw: names of ingredients in the freezer (decision 0036);
    kcal: of one portion of the recipe, for the day total (decision 0066), None if unknown."""
    return with_kcal(plan_entries(start, days))


def with_kcal(entries):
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


@router.post("/api/plan")
def add_plan(b: PlanIn):
    """Plan a recipe on one or several days, servings each (default: the recipe's). With meal_prep, servings are
    cooked once on the first day; the household eats from them, and the other days are leftover entries with
    what is left (not shopped for; decision 0078). A day with nothing left is refused."""
    days = sorted(set(b.days or ([b.day] if b.day else [])))
    if not days:
        raise HTTPException(400, "Mindestens einen Tag auswählen")
    if (b.recipe_id is None) == (b.title is None):
        raise HTTPException(400, "Rezept oder Text nötig")
    if b.title is not None:  # a reminder without recipe: no servings, nothing to shop or to prep
        with tx() as c:
            ids = [insert_plan(c, d, None, None, meal=b.meal, title=b.title) for d in days]
        return {"id": ids[0], "ids": ids}
    with tx() as c:
        rec = run(c, "SELECT servings FROM recipes WHERE id=?", b.recipe_id)
        if not rec:
            raise HTTPException(404, "Rezept nicht gefunden")
        per_day = b.servings or default_servings(rec[0]["servings"])
        if b.leftover_of is not None:
            if len(days) > 1 or not run(c, "SELECT id FROM plan WHERE id=? AND leftover_of IS NULL", b.leftover_of):
                raise HTTPException(400, "Kochtag für die Reste nicht gefunden")
            return {"id": (pid := insert_plan(c, days[0], b.recipe_id, per_day, b.leftover_of, b.meal)), "ids": [pid]}
        if b.meal_prep and len(days) > 1:
            split = shares(per_day, len(days), household(c))
            if (empty := next((d for d, n in zip(days, split, strict=True) if not n), None)) is not None:
                raise HTTPException(400, f"Für {GERMAN_DAYS[empty.weekday()]} bleibt nichts übrig: mehr Portionen kochen "
                                         "oder weniger Tage wählen.")
            cook = insert_plan(c, days[0], b.recipe_id, per_day, meal=b.meal)
            ids = [cook] + [insert_plan(c, d, b.recipe_id, n, cook, b.meal) for d, n in zip(days[1:], split[1:], strict=True)]
        else:
            ids = [insert_plan(c, d, b.recipe_id, per_day, meal=b.meal) for d in days]
    return {"id": ids[0], "ids": ids}


@router.get("/api/plan/suggestions")
def plan_suggestions(start: date, days: Annotated[int, Query(ge=1, le=31)] = 7,
                     limit: Annotated[int, Query(ge=1, le=30)] = 6, offset: Annotated[int, Query(ge=0)] = 0,
                     tag: str | None = None):
    """"Was kochen wir?": well rated recipes not cooked for a while (decision 0028). Recipes planned in
    the range or cooked in the last RECENT_DAYS are left out; unrated counts as 3 stars. offset pages
    through the ranking ("Andere Vorschläge"), tag keeps recipes with that tag (decision 0030)."""
    with tx() as c:
        return [ideas.public(r) for r in ideas.suggestions(c, start, days, tag)[offset:offset + limit]]


@router.get("/api/plan/with")
def plan_with(have: Annotated[str, Query(min_length=1, max_length=500)]):
    """"Was kann ich damit kochen?" (decision 0064): have is what is at home, comma-separated. Recipes that
    use the most of it first, each with uses (the entered foods it needs) and missing (what else, without
    pantry staples and spices)."""
    with tx() as c:
        return ideas.with_what(c, have.split(","))


@router.get("/api/household")
def get_household():
    """How many people eat (decision 0074): the default servings everywhere; null = each recipe's own."""
    with tx() as c:
        return {"persons": household(c)}


@router.put("/api/household")
def put_household(b: HouseholdIn):
    with tx() as c:
        set_household(c, b.persons)
    return {"persons": b.persons}


@router.get("/api/plan/fill")
def fill_choices():
    """The choices of the last "Woche füllen" (decision 0073): {collections, meal}."""
    with tx() as c:
        return ideas.fill_options(c)


@router.post("/api/plan/fill")
def fill_plan(b: PlanFillIn):
    """"Woche füllen" (decisions 0064, 0073): a suggestion on every free day from today on, the main
    ingredient varying, in season, from the chosen collections, in the chosen slot, with the given servings
    (else the recipe's, decision 0078); collections and slot are kept for next time
    → {added, ids, empty} (ids for undo; empty: days no suggestion fitted)."""
    collections = list(dict.fromkeys(b.collections))
    with tx(immediate=True) as c:
        ideas.store_fill_options(c, collections, b.meal)
        ids, empty = ideas.fill_week(c, b.start, b.days, collections=collections, meal=b.meal, servings=b.servings)
    return {"added": len(ids), "ids": ids, "empty": empty}


@router.post("/api/plan/{pid}/swap")
def swap_plan(pid: int, b: PlanSwapIn):
    """"Anderes Rezept" (decision 0064): the next suggestion for this entry's week instead of its recipe;
    leftover days and the shopping list follow, the servings stay → the new recipe."""
    with tx(immediate=True) as c:
        if not (row := run(c, "SELECT recipe_id, leftover_of FROM plan WHERE id=?", pid)):
            raise HTTPException(404, "Planeintrag nicht gefunden")
        if row[0]["recipe_id"] is None or row[0]["leftover_of"] is not None:
            raise HTTPException(400, "Nur ein geplantes Rezept lässt sich tauschen, keine Reste und keine eigenen Einträge.")
        if (recipe := ideas.swap(c, pid, b.skip)) is None:
            raise HTTPException(404, "Kein weiterer Vorschlag für diese Woche.")
    return recipe


@router.post("/api/plan/copy")
def copy_plan(b: PlanCopyIn):
    """Copy the plan of [source, source+days) to target; meal prep links are kept within the range."""
    shift = b.target - b.source
    if not shift:
        raise HTTPException(400, "Quell- und Zielwoche sind gleich")
    with tx() as c:
        rows = run(c, "SELECT id,day,recipe_id,servings,leftover_of,meal,title FROM plan WHERE day>=? AND day<? ORDER BY day,id",
                   b.source.isoformat(), (b.source + timedelta(days=b.days)).isoformat())
        new_ids = {}
        for r in rows:  # cook days come before their leftovers
            new_ids[r["id"]] = insert_plan(c, date.fromisoformat(r["day"]) + shift, r["recipe_id"], r["servings"],
                                           new_ids.get(r["leftover_of"]), r["meal"], r["title"])
    return {"added": len(rows), "ids": list(new_ids.values())}  # ids: for undo


@router.put("/api/plan/{pid}")
def update_plan(pid: int, b: PlanMoveIn):
    """Move an entry to another day and/or change its servings (the list keeps its own servings),
    or the text of an entry without recipe."""
    with tx() as c:
        if not (row := run(c, "SELECT recipe_id,thaw FROM plan WHERE id=?", pid)):
            raise HTTPException(404, "Planeintrag nicht gefunden")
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
    return {"ok": True}


@router.post("/api/plan/{pid}/more")
def cook_more(pid: int, b: PlanMoreIn):
    """"N Portionen fehlen" (decision 0078): cook more on the entry's cook day. A leftover day gets them too;
    a cook day on the shopping list buys for them."""
    with tx() as c:
        if not (row := run(c, "SELECT recipe_id,leftover_of FROM plan WHERE id=?", pid)) or row[0]["recipe_id"] is None:
            raise HTTPException(404, "Planeintrag nicht gefunden")
        cook = row[0]["leftover_of"] or pid
        run(c, "UPDATE plan SET servings=min(100,servings+?) WHERE id IN (?,?)", b.servings, cook, pid)
        if run(c, "SELECT id FROM shopping_recipes WHERE plan_id=?", cook):
            run(c, "UPDATE shopping_recipes SET servings=min(100,servings+?) WHERE plan_id=?", b.servings, cook)
            rebuild_list(c)
    return {"ok": True}


@router.delete("/api/plan/{pid}")
def del_plan(pid: int):
    """Delete an entry; leftover entries of a deleted cook day become ordinary meals."""
    with tx() as c:
        run(c, "DELETE FROM shopping_recipes WHERE plan_id=?", pid)
        run(c, "DELETE FROM plan WHERE id=?", pid)
        run(c, "UPDATE plan SET leftover_of=NULL WHERE leftover_of=?", pid)
        rebuild_list(c)
    return {"ok": True}
