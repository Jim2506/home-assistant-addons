"""The weekly plan."""
import json
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app import plan
from app.db import q, run, tx
from app.models import PlanCopyIn, PlanIn, PlanMoveIn, unique_names
from app.plan import insert_plan, plan_entries, set_thaw
from app.shopping import rebuild_list

router = APIRouter()


@router.get("/api/plan")
def get_plan(start: date, days: Annotated[int, Query(ge=1, le=62)] = 7):
    """Plan entries in range (see plan_rows); thaw: names of ingredients in the freezer (decision 0036)."""
    return plan_entries(start, days)


@router.post("/api/plan")
def add_plan(b: PlanIn):
    """Plan a recipe on one or several days. With meal_prep, the first day is the cook day with
    the servings of all days; the others are leftover entries (not shopped for)."""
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
        per_day = b.servings or rec[0]["servings"] or 1
        if b.leftover_of is not None:
            if len(days) > 1 or not run(c, "SELECT id FROM plan WHERE id=? AND leftover_of IS NULL", b.leftover_of):
                raise HTTPException(400, "Kochtag für die Reste nicht gefunden")
            return {"id": (pid := insert_plan(c, days[0], b.recipe_id, per_day, b.leftover_of, b.meal)), "ids": [pid]}
        if b.meal_prep and len(days) > 1:
            cook = insert_plan(c, days[0], b.recipe_id, per_day * len(days), meal=b.meal)
            ids = [cook] + [insert_plan(c, d, b.recipe_id, per_day, cook, b.meal) for d in days[1:]]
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
    today = date.today()
    rows = q(
        "SELECT r.id,r.title,r.thumbnail,r.rating,r.collection,r.servings,r.tags,"
        "(SELECT MAX(p.day) FROM plan p WHERE p.recipe_id=r.id AND p.day<=?) last_cooked,"
        "EXISTS(SELECT 1 FROM plan p WHERE p.recipe_id=r.id AND p.day>=? AND p.day<?) planned FROM recipes r",
        today.isoformat(), start.isoformat(), (start + timedelta(days=days)).isoformat())

    def score(r):
        since = (today - date.fromisoformat(r["last_cooked"])).days if r["last_cooked"] else plan.NEVER_COOKED_DAYS
        return (r["rating"] or 3) * 10 + min(since, 90) / 3

    fresh = [r for r in rows if not r["planned"] and not (
        r["last_cooked"] and (today - date.fromisoformat(r["last_cooked"])).days < plan.RECENT_DAYS)]
    if tag:
        fresh = [r for r in fresh if tag.casefold() in (t.casefold() for t in json.loads(r["tags"] or "[]"))]
    fresh.sort(key=lambda r: (-score(r), -r["id"]))
    return [{k: v for k, v in r.items() if k not in ("planned", "tags")} for r in fresh[offset:offset + limit]]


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


@router.delete("/api/plan/{pid}")
def del_plan(pid: int):
    """Delete an entry; leftover entries of a deleted cook day become ordinary meals."""
    with tx() as c:
        run(c, "DELETE FROM shopping_recipes WHERE plan_id=?", pid)
        run(c, "DELETE FROM plan WHERE id=?", pid)
        run(c, "UPDATE plan SET leftover_of=NULL WHERE leftover_of=?", pid)
        rebuild_list(c)
    return {"ok": True}
