"""Recipes as stored and as the API answers them; the ingredient names over all recipes."""
import json
from collections import Counter

from fastapi import HTTPException
from pydantic import BaseModel

from app.db import q, run, tx
from app.models import RecipeIn
from app.nutrition import with_nutrition
from app.names import name_key


def parse_recipe(r):
    r["ingredients"] = json.loads(r["ingredients"])
    r["steps"] = json.loads(r["steps"])
    r["tags"] = json.loads(r.get("tags") or "[]")
    r["facts"] = json.loads(r.get("facts") or "null")
    r["also_in"] = json.loads(r.get("also_in") or "[]")  # the other collections (decision 0071)
    r["seasons"] = json.loads(r.get("seasons") or "null")  # None: not determined yet (decision 0078)
    return r


def get_recipe(rid):
    """One recipe; its ingredients carry the linked product, nutrition is the value to show (decision 0034)."""
    r = q("SELECT * FROM recipes WHERE id=?", rid)
    if not r:
        raise HTTPException(404, "Rezept nicht gefunden")
    return with_nutrition(parse_recipe(r[0]))


def seasons_json(seasons):
    """A list of seasons -> stored JSON in calendar order; None stays None (not determined)."""
    from app.importer import SEASONS
    return None if seasons is None else json.dumps([s for s in SEASONS if s in seasons], ensure_ascii=False)


def facts_json(f):
    """FactsIn or the importer's dict -> stored JSON; None when there is no value at all."""
    if f is None:
        return None
    d = f.model_dump() if isinstance(f, BaseModel) else dict(f)
    if d.get("nutrition") and not any(v is not None for v in d["nutrition"].values()):
        d["nutrition"] = None
    if d.get("prep_minutes") is None and d.get("cook_minutes") is None and not d.get("nutrition"):
        return None
    return json.dumps(d, ensure_ascii=False)


def recipe_values(b: RecipeIn, collection):
    return (b.title, b.servings, collection, b.source_url,
            json.dumps([i.model_dump() for i in b.ingredients], ensure_ascii=False),
            json.dumps(b.steps, ensure_ascii=False))


def known_ingredient_names():
    """Ingredient names used in recipes, most frequent first; per name (case ignored) its most used spelling."""
    counts = Counter()
    for row in q("SELECT ingredients FROM recipes"):
        counts.update(i["name"].strip() for i in json.loads(row["ingredients"]) if i.get("name", "").strip())
    best = {}
    for name, _ in counts.most_common():
        best.setdefault(name_key(name), name)
    return list(best.values())


def recipe_ingredients(c):
    """(recipe id, parsed ingredient list) of every recipe."""
    return [(r["id"], json.loads(r["ingredients"])) for r in run(c, "SELECT id, ingredients FROM recipes")]


def ingredient_list():
    """Ingredient names over all recipes, case ignored: most used spelling, number of recipes, main category."""
    names, recipes, categories = {}, {}, {}
    with tx() as c:
        rows = recipe_ingredients(c)
    for rid, ings in rows:
        for i in ings:
            name = (i.get("name") or "").strip()
            if not name:
                continue
            key = name_key(name)
            names.setdefault(key, Counter())[name] += 1
            recipes.setdefault(key, set()).add(rid)
            categories.setdefault(key, Counter())[i.get("category") or "Sonstiges"] += 1
    return [{"name": names[k].most_common(1)[0][0], "recipes": len(recipes[k]),
             "category": categories[k].most_common(1)[0][0]} for k in names]
