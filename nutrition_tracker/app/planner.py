"""With the Essensplaner (decision 0042): its recipes as the tracker shows them, and calls to it.

Its recipes appear under Rezepte ("aus dem Essensplaner"), "Gegessen?" in its planner records a
portion here, and it keeps its ingredient links to the products here. It calls api/link/... over the
internal network; the tracker calls its api/link/recipes.
"""
from fastapi import HTTPException

from app import link, products, state
from app.nutrition import portion_basis

MEAL_SLOTS = {"Frühstück": "morning", "Mittag": "noon", "Abend": "evening"}  # the Essensplaner's meals
SLOT_TIME = {"morning": "08:00", "noon": "12:30", "evening": "19:00"}  # for days other than today


def planner_image(thumbnail):
    """The Essensplaner's picture, through the tracker (the browser only reaches the tracker)."""
    return "planner/" + thumbnail if (thumbnail or "").startswith("thumbs/") else None


def planner_out(r):
    """An Essensplaner recipe as the tracker lists it: values per portion and a basis for the diary."""
    n = r["nutrition"]
    per = {k: n.get(k) for k in products.MACROS}
    return {"id": r["id"], "planner": True, "name": r["title"], "brand": None, "image": planner_image(r.get("thumbnail")),
            "servings": r["servings"], "collection": r.get("collection"), "estimated": n.get("basis") == "estimate",
            "per_portion": {**dict.fromkeys(products.NUTRIENTS), **per}, "basis": portion_basis(per)}


def planner_call(method, path, **kwargs):
    try:
        r = state.PLANNER.call(method, path, **kwargs)
    except link.Unavailable:
        raise HTTPException(502, "Der Essensplaner ist gerade nicht erreichbar.") from None
    if not r.ok:
        detail = r.json().get("detail") if r.headers.get("content-type", "").startswith("application/json") else None
        raise HTTPException(r.status_code, detail or "Der Essensplaner hat die Anfrage abgelehnt.")
    return r


def planner_recipe(rid):
    return planner_out(planner_call("GET", f"/api/link/recipes/{rid}").json())
