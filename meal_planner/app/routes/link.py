"""Calls of the Ernährungstagebuch to this add-on (/api/link/..., decision 0042): its recipes for "Gegessen?".

Only the Ernährungstagebuch may call these (decision 0044). The only_ingress middleware already refuses
everyone else; the router's dependency says the same here, so the boundary is visible where the routes are.
"""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app import state
from app.db import q
from app.nutrition import known_values, with_nutrition
from app.plan import plan_rows
from app.recipes import get_recipe, parse_recipe


def only_partner(request: Request):
    """403 unless the caller is the Ernährungstagebuch (link.Partner.admits)."""
    if not state.TRACKER.admits(request.url.path, request.client.host if request.client else ""):
        raise HTTPException(403, "Nur das Ernährungstagebuch darf das.")


router = APIRouter(dependencies=[Depends(only_partner)])


def link_recipe_out(r):
    return {k: r.get(k) for k in ("id", "title", "servings", "thumbnail", "collection", "nutrition")}


@router.get("/api/link/recipes")
def link_recipes():
    """For the Ernährungstagebuch: the recipes whose kcal per serving are known, with their nutrition."""
    known = known_values()
    found = [with_nutrition(parse_recipe(r), known) for r in q("SELECT * FROM recipes ORDER BY title COLLATE NOCASE")]
    return [link_recipe_out(r) for r in found if r["nutrition"] and r["nutrition"].get("kcal") is not None]


@router.get("/api/link/plan")
def link_plan(start: date, days: Annotated[int, Query(ge=1, le=366)] = 366):
    """For the Ernährungstagebuch's restore (decision 0075): the plan entries with a recipe in [start, start +
    days), so a restored "Gegessen?" finds its plan entry again."""
    return [{"id": p["id"], "day": p["day"], "recipe_id": p["recipe_id"], "title": p["title"]}
            for p in plan_rows(start, days) if p["recipe_id"] is not None]


@router.get("/api/link/recipes/{rid}")
def link_recipe(rid: int):
    r = get_recipe(rid)
    if not r["nutrition"] or r["nutrition"].get("kcal") is None:
        raise HTTPException(404, f"Für „{r['title']}“ sind keine kcal bekannt.")
    return link_recipe_out(r)
