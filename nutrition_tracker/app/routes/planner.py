"""What the tracker asks of the Essensplaner (decision 0042): its recipes and their pictures. Its calls
to the tracker are in routes/link.py."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from fastapi.responses import Response

from app import link, state
from app.planner import planner_json, planner_out, planner_recipe

router = APIRouter()

@router.get("/api/planner/recipes")
def planner_recipes(text: Annotated[str, Query(alias="q", max_length=200)] = ""):
    """The Essensplaner's recipes with known kcal, by title; [] without the Essensplaner."""
    if not state.planner.available():
        return []
    words = [w.casefold() for w in text.split()]
    answer = planner_json("GET", "/api/link/recipes")
    found = [r for r in map(planner_out, answer if isinstance(answer, list) else []) if r]
    return [r for r in found if all(w in r["name"].casefold() for w in words)]


@router.get("/api/planner/recipes/{rid}")
def planner_recipe_one(rid: int):
    return planner_recipe(rid)


@router.get("/planner/thumbs/{name}")
def planner_thumb(name: Annotated[str, Path(pattern=link.PICTURE_NAME)]):
    """Pictures of the Essensplaner's recipes; always as a JPEG (decision 0082)."""
    if (data := state.planner.picture(name)) is None:
        raise HTTPException(404, "Bild nicht gefunden")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})
