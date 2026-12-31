"""The planner's own calls to the Ernährungstagebuch (decision 0042): "Gegessen?" and product pictures."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request
from fastapi.responses import Response

from app import link, products, state
from app.db import q
from app.models import EatenIn
from app.plan import plan_rows
from app.recipes import get_recipe
from app.tracker_bridge import products_wait, tracker_json

router = APIRouter()


@router.get("/tracker/thumbs/{name}")
def tracker_thumb(name: Annotated[str, Path(pattern=link.PICTURE_NAME)]):
    """Pictures of the Ernährungstagebuch's products; always as a JPEG (decision 0082)."""
    if (data := state.tracker.picture(name)) is None:
        raise HTTPException(404, "Bild nicht gefunden")
    return Response(data, media_type="image/jpeg")


@router.get("/api/tracker")
def tracker_status():
    """linked: the Ernährungstagebuch is installed and running. products_wait: it isn't running, and the products live
    there, so they can't be changed (decision 0105)."""
    return {"linked": state.tracker.available(), "products_wait": products_wait()}


@router.get("/api/tracker/eaten")
def tracker_eaten(request: Request, start: date, days: Annotated[int, Query(ge=1, le=62)] = 7):
    """{linked, eaten: {plan id: diary entry id}}: the plan entries in range the person recorded as eaten."""
    if not state.tracker.available():
        return {"linked": False, "eaten": {}}
    plans = ",".join(str(p["id"]) for p in plan_rows(start, days))
    try:
        return {"linked": True, "eaten": tracker_json("GET", "/api/link/eaten", request, params={"plans": plans}) if plans else {}}
    except HTTPException:
        return {"linked": True, "eaten": {}}  # it doesn't answer: the planner shows no marks


@router.post("/api/tracker/eaten")
def tracker_record(b: EatenIn, request: Request):
    """Records one portion in the Ernährungstagebuch, for the HA user who taps it; returns the diary entry."""
    if b.plan_id is not None:
        rows = q("SELECT p.day, p.meal, p.recipe_id, coalesce(r.title,p.title) title FROM plan p "
                 "LEFT JOIN recipes r ON r.id=p.recipe_id WHERE p.id=?", b.plan_id)
        if not rows:
            raise HTTPException(404, "Planeintrag nicht gefunden")
        day, meal, rid, title = rows[0]["day"], rows[0]["meal"], rows[0]["recipe_id"], rows[0]["title"]
    elif b.recipe_id is not None:
        day, meal, rid, title = date.today().isoformat(), None, b.recipe_id, None
    else:
        raise HTTPException(400, "Bitte einen Planeintrag oder ein Rezept angeben.")
    values, thumbnail = {}, None
    if rid is not None:
        r = get_recipe(rid)
        title, thumbnail, n = r["title"], r["thumbnail"], r["nutrition"] or {}
        if n.get("kcal") is not None:
            values = {k: n.get(k) for k in products.MACROS}
    if not values:
        if b.kcal is None:
            raise HTTPException(409, f"Für „{title}“ sind keine kcal bekannt.")
        values = {"kcal": b.kcal}
    body = {"plan_id": b.plan_id, "recipe_id": rid, "day": day, "meal": meal, "name": title, "thumbnail": thumbnail,
            "portions": 1, **values}
    return tracker_json("POST", "/api/link/eaten", request, json=body)


@router.delete("/api/tracker/entries/{eid}")
def tracker_undo(eid: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{8,64}$")], request: Request):
    """Takes a recorded meal out of the diary again."""
    return tracker_json("DELETE", f"/api/link/entries/{eid}", request)
