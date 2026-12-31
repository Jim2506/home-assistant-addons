"""The weekly plan."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app import ideas, plan
from app.db import run, tx
from app.household import default_servings, household, set_household
from app.models import HouseholdIn, PlanCopyIn, PlanFillIn, PlanIn, PlanMoreIn, PlanMoveIn, PlanSwapIn

router = APIRouter()


@router.get("/api/plan")
def get_plan(start: date, days: Annotated[int, Query(ge=1, le=62)] = 7):
    """Plan entries in range (see plan_rows); thaw: names of ingredients in the freezer (decision 0036);
    kcal: of one portion of the recipe, for the day total (decision 0066), None if unknown."""
    return plan.with_kcal(plan.plan_entries(start, days))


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
        if b.leftover_of is not None:
            raise HTTPException(400, "Ein Eintrag ohne Rezept kann keine Reste eines Kochtags sein")
        with tx() as c:
            ids = [plan.insert_plan(c, d, None, None, meal=b.meal, title=b.title) for d in days]
        return {"id": ids[0], "ids": ids}
    with tx(immediate=True) as c:
        rec = run(c, "SELECT servings FROM recipes WHERE id=?", b.recipe_id)
        if not rec:
            raise HTTPException(404, "Rezept nicht gefunden")
        ids = plan.plan_recipe(c, days, b.recipe_id, b.servings or default_servings(rec[0]["servings"]), b.meal,
                               b.meal_prep, b.leftover_of)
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
    (else the recipe's, decision 0078); with a household size the surplus becomes Reste-Tage (feature 0002);
    collections and slot are kept for next time
    → {added, ids, empty, leftover_days} (added: recipes cooked; ids for undo, leftover entries too;
    empty: days no suggestion fitted; leftover_days: Reste-Tage planned)."""
    collections = list(dict.fromkeys(b.collections))
    with tx(immediate=True) as c:
        ideas.store_fill_options(c, collections, b.meal)
        ids, added, empty, leftover_days = ideas.fill_week(c, b.start, b.days, collections=collections, meal=b.meal,
                                                           servings=b.servings)
    return {"added": added, "ids": ids, "empty": empty, "leftover_days": leftover_days}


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
    with tx(immediate=True) as c:
        ids = plan.copy_days(c, b.source, b.days, shift)
    return {"added": len(ids), "ids": ids}  # ids: for undo


@router.put("/api/plan/{pid}")
def update_plan(pid: int, b: PlanMoveIn):
    """Move an entry to another day and/or change its servings (the list keeps its own servings),
    or the text of an entry without recipe."""
    with tx(immediate=True) as c:
        plan.change_entry(c, pid, b)
    return {"ok": True}


@router.post("/api/plan/{pid}/more")
def cook_more(pid: int, b: PlanMoreIn):
    """"N Portionen fehlen" (decision 0078): cook more on the entry's cook day. A leftover day gets them too;
    a cook day on the shopping list buys for them."""
    with tx(immediate=True) as c:
        plan.cook_more(c, pid, b.servings)
    return {"ok": True}


@router.delete("/api/plan/{pid}")
def del_plan(pid: int):
    """Delete an entry; leftover entries of a deleted cook day become ordinary meals. Answers what the undo needs:
    leftovers, the ids that became ordinary meals; recipes and items for restore: the entry's list recipe and the
    ticked or hidden items it takes with it (BUG-171)."""
    with tx(immediate=True) as c:
        leftovers, recipes, items = plan.delete_entry(c, pid)
    return {"ok": True, "leftovers": leftovers, "recipes": recipes, "items": items}
