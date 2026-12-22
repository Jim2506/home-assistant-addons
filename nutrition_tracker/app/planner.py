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


PORTION_LIMITS = {"kcal": 10000}  # per portion; everything else is grams, at most 1000


def planner_out(r):
    """An Essensplaner recipe as the tracker lists it: values per portion and a basis for the diary.
    Checked like any outside input (review ARCH-4); None without an id or title."""
    if not isinstance(r, dict) or type(r.get("id")) is not int or not products.text(r.get("title")):
        return None
    n = r.get("nutrition") if isinstance(r.get("nutrition"), dict) else {}
    per = {k: products.number(n.get(k), PORTION_LIMITS.get(k, 1000)) for k in products.MACROS}
    servings = r.get("servings")
    return {"id": r["id"], "planner": True, "name": products.text(r["title"]), "brand": None,
            "image": planner_image(products.text(r.get("thumbnail"), 500)),
            "servings": servings if type(servings) is int and servings > 0 else None,
            "collection": products.text(r.get("collection")) or None, "estimated": n.get("basis") == "estimate",
            "per_portion": {**dict.fromkeys(products.NUTRIENTS), **per}, "basis": portion_basis(per)}


def planner_call(method, path, **kwargs):
    try:
        r = state.planner.call(method, path, **kwargs)
    except link.Unavailable:
        raise HTTPException(502, "Der Essensplaner ist gerade nicht erreichbar.") from None
    if not r.ok:
        try:
            detail = r.json().get("detail")
        except (ValueError, AttributeError):  # an HTML error page, or not an object
            detail = None
        raise HTTPException(r.status_code, detail if isinstance(detail, str) else "Der Essensplaner hat die Anfrage abgelehnt.")
    return r


def planner_json(method, path, **kwargs):
    """planner_call's answer as JSON; one that isn't becomes a German 502, not a 500 (review NT-10)."""
    r = planner_call(method, path, **kwargs)
    try:
        return r.json()
    except ValueError:
        raise HTTPException(502, "Der Essensplaner hat unerwartet geantwortet.") from None


def planner_plan(start, days):
    """The Essensplaner's plan entries with a recipe in [start, start + days) as [{id, day, recipe_id, title}]
    (decision 0075); None if it can't be asked. Checked like any outside input."""
    try:
        r = state.planner.call("GET", "/api/link/plan", params={"start": start.isoformat(), "days": days}, timeout=30)
        data = r.json() if r.ok else None
    except (link.Unavailable, ValueError):
        return None
    if not isinstance(data, list):
        return None
    return [p for p in data if isinstance(p, dict) and type(p.get("id")) is int and type(p.get("recipe_id")) is int
            and isinstance(p.get("day"), str) and isinstance(p.get("title"), str)]


def planner_recipe(rid):
    if not (r := planner_out(planner_json("GET", f"/api/link/recipes/{rid}"))):
        raise HTTPException(502, "Der Essensplaner hat ein unbrauchbares Rezept geschickt.")
    return r
