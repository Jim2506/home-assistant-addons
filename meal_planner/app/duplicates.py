"""Recipes that are probably the same (decision 0068): the same title, or mostly the same ingredients.
Pairs the household marked as no duplicates are left out (table not_duplicates)."""
import json
import re
from itertools import combinations

from app import similar
from app.db import q, run, tx
from app.names import name_key

SPICES = "Gewürze, Öle & Soßen"  # salt, oil and pepper are in nearly every recipe: they say nothing
MIN_INGREDIENTS = 4  # fewer (besides spices): too little to compare
MIN_SHARED = 0.75  # share of the ingredients both have (Jaccard) from which two recipes count as the same


def title_key(title):
    """The title without case, punctuation and extra spaces: "Chili sin Carne!" = "chili sin carne"."""
    return " ".join(re.sub(r"[^\w]+", " ", name_key(title).replace("ß", "ss")).split())


def ingredient_key(name):
    """One key for an ingredient however it is written: plural, portion words ("Knoblauchzehen") and the
    synonyms of similar.py are the same ingredient here."""
    plain = similar.without_portion(name_key(name))
    group = similar.synonym_group(plain)
    return f"#{group}" if group is not None else similar.stem(plain)


def ingredient_keys(ingredients):
    return {ingredient_key(i["name"]) for i in ingredients
            if (i.get("name") or "").strip() and i.get("category") != SPICES}


def overlap(a, b):
    """Share of the ingredients both have, 0 when one of them has too few to compare."""
    if len(a) < MIN_INGREDIENTS or len(b) < MIN_INGREDIENTS:
        return 0.0
    return len(a & b) / len(a | b)


def reason(x, y):
    """"title", "ingredients" or None for two recipes as compared here ({title, keys})."""
    if x["title"] and x["title"] == y["title"]:
        return "title"
    return "ingredients" if overlap(x["keys"], y["keys"]) >= MIN_SHARED else None


def comparable():
    return [{"id": r["id"], "name": r["title"], "thumbnail": r["thumbnail"], "title": title_key(r["title"]),
             "keys": ingredient_keys(json.loads(r["ingredients"] or "[]"))}
            for r in q("SELECT id, title, thumbnail, ingredients FROM recipes ORDER BY id")]


def not_duplicates():
    return {(r["a"], r["b"]) for r in q("SELECT a, b FROM not_duplicates")}


def pairs():
    """Possible duplicates: [{a: {id, title, thumbnail}, b: {...}, reason}], the older recipe as a."""
    marked = not_duplicates()
    out = []
    for x, y in combinations(comparable(), 2):
        if (x["id"], y["id"]) not in marked and (why := reason(x, y)):
            out.append({"a": shown(x), "b": shown(y), "reason": why})
    return out


def shown(r):
    return {"id": r["id"], "title": r["name"], "thumbnail": r["thumbnail"]}


def similar_to(rid):
    """The first other recipe that looks like the same as recipe rid, or None (the import's warning)."""
    recipes = comparable()
    new = next((r for r in recipes if r["id"] == rid), None)
    if new is None:
        return None
    return next((shown(r) for r in recipes if r["id"] != rid and reason(new, r)), None)


def mark_not_duplicate(a, b):
    """False when one of the recipes doesn't exist."""
    a, b = sorted((a, b))
    with tx(immediate=True) as c:
        if len(run(c, "SELECT id FROM recipes WHERE id IN (?,?)", a, b)) < 2:
            return False
        run(c, "INSERT OR IGNORE INTO not_duplicates(a, b) VALUES(?,?)", a, b)
    return True
