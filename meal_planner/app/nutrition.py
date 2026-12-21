"""Nutrition of recipes from their ingredients: linked products and generic values (decision 0034)."""
import json

from app import importer, products, state
from app.db import q, run, tx
from app.product_store import product_out
from app.tracker_bridge import in_tracker
from app.names import name_key

ESTIMATE_BATCH = 40  # ingredient names per model call


def linked_products():
    """The linked products by ingredient name key. They are the Ernährungstagebuch's once they moved
    there (decision 0042)."""
    if in_tracker(move=False):  # a read path: no move here (review MP-5)
        links = q("SELECT key, product_id FROM tracker_products")
        found = state.tracker_products.get()
        return {row["key"]: found[row["product_id"]] for row in links if row["product_id"] in found}
    return {p.pop("key"): product_out(p) for p in q("SELECT l.key, p.* FROM ingredient_products l JOIN products p ON p.id = l.product_id")}


def known_values():
    """(products, estimates) by name key: the linked products and the generic values."""
    ests = {e["key"]: {**e, "unit_grams": json.loads(e["unit_grams"] or "{}")} for e in q("SELECT * FROM ingredient_estimates")}
    return linked_products(), ests


def product_label(p):
    """A linked product as the recipe and the shopping list show it under an ingredient."""
    return {k: p[k] for k in ("id", "name", "brand", "image")} if p else None


def needs_estimates(r, prods, ests):
    """{key: {name, units}} for ingredients of a recipe that still lack generic values or a weight for their unit."""
    need = {}
    for i in r["ingredients"]:
        name = (i.get("name") or "").strip()
        if not name or i.get("amount") is None:
            continue
        key, unit = name_key(name), i.get("unit") or "Stk."
        product, estimate = prods.get(key), ests.get(key)
        has_values = (product and product.get("kcal") is not None) or estimate
        weighed = (unit not in products.COUNTED or products.ingredient_grams(i, product) is not None
                   or (estimate and unit in estimate["unit_grams"]))
        if not has_values or not weighed:
            entry = need.setdefault(key, {"name": name, "units": set()})
            if unit in products.COUNTED:
                entry["units"].add(unit)
    return need


def fill_estimates(recipes):
    """Ask the model for generic values of the ingredients of these recipes that have none yet. A name or unit
    the model leaves open is stored as unknown, so it isn't asked for again."""
    items = missing_estimates(recipes)
    for batch in estimate_batches(items):
        store_estimates(batch, importer.estimate_ingredients(batch))
    return len(items)


def missing_estimates(recipes):
    """[{name, units}] of the ingredients of these recipes that lack generic values or a unit's weight."""
    prods, ests = known_values()
    need = {}
    for r in recipes:
        for key, e in needs_estimates(r, prods, ests).items():
            need.setdefault(key, {"name": e["name"], "units": set()})["units"] |= e["units"]
    return [{"name": e["name"], "units": sorted(e["units"])} for e in need.values()]


def estimate_batches(items):
    """items in the portions one request asks for."""
    return [items[start:start + ESTIMATE_BATCH] for start in range(0, len(items), ESTIMATE_BATCH)]


def store_estimates(items, answer):
    """Store the model's answer for items; a name or unit it left open is stored as unknown."""
    ests = known_values()[1]
    with tx() as c:
        for item in items:
            key = name_key(item["name"])
            old, new = ests.get(key), answer.get(key) or {}
            unit_grams = {**(old or {}).get("unit_grams", {}), **dict.fromkeys(item["units"]), **new.get("unit_grams", {})}
            values = {k: new.get(k) if new else (old or {}).get(k) for k in products.MACROS}
            run(c, "INSERT OR REPLACE INTO ingredient_estimates(key,name,kcal,protein,carbs,fat,unit_grams) "
                   "VALUES(?,?,?,?,?,?,?)", key, item["name"], *values.values(), json.dumps(unit_grams, ensure_ascii=False))


def with_nutrition(r, known=None):
    """Adds the linked product to each ingredient and r["nutrition"]: the values per serving to show.
    Calculated from the ingredients when a product of the household is involved, or when there are no other
    values, or when the other values are only the model's whole-dish guess and every ingredient could be counted.
    Otherwise the values of the source (or typed in) stay. basis: ingredients, source or estimate.
    known: known_values(), when it is called for many recipes."""
    prods, ests = known or known_values()
    for i in r["ingredients"]:
        i["product"] = product_label(prods.get(name_key(i.get("name"))))
    calc = products.recipe_nutrition(r, prods, ests)
    facts = r.get("facts") or {}
    given = facts.get("nutrition") if facts.get("nutrition") and any(v is not None for v in facts["nutrition"].values()) else None
    if calc and (calc["products"] or not given or (facts.get("nutrition_estimated") and not calc["missing"])):
        r["nutrition"] = {**calc, "basis": "ingredients"}
    elif given:
        r["nutrition"] = {**given, "basis": "estimate" if facts.get("nutrition_estimated") else "source"}
    else:
        r["nutrition"] = None
    return r
