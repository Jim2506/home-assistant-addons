"""Recipe nutrition from ingredients (decision 0034, .docs/nutrition-tracking.md): grams of a recipe
ingredient and the nutrition per serving of a recipe, calculated from the products linked to its
ingredients or, for the others, from generic estimates per ingredient name. Open Food Facts and EAN
checks are in off.py (shared with the Ernährungstagebuch, decision 0049).
"""
import requests  # noqa: F401  (tests stub products.requests.get)

from app.names import name_key
from app.off import (  # noqa: F401  (used as products.*)
    KJ_PER_KCAL, MACROS, NUTRIENT_LIMITS, NUTRIENTS, OFF_FIELDS, OFF_KEYS, OFF_SEARCH_URL, OFF_URL, SEARCH_RESULTS, USER_AGENT,
    Busy, lookup_off, nutrients_of, number, off_draft, photo_draft, search_off, text, valid_ean,
)


# --- Grams of an ingredient ------------------------------------------------------------------
# Grams per level tablespoon for common ingredients (a teaspoon is a third); the same table as
# js/units.js, which folds spoons on the shopping list. Others count as 15 g (water-like).
GRAMS_PER_EL = {
    "butter": 15, "mehl": 10, "zucker": 15, "puderzucker": 10, "brauner zucker": 15, "honig": 20, "kakao": 8,
    "kakaopulver": 8, "speisestärke": 10, "stärke": 10, "haferflocken": 8, "quark": 20, "frischkäse": 20,
    "schmand": 20, "saure sahne": 20, "joghurt": 18, "senf": 15, "tomatenmark": 20, "erdnussbutter": 16,
    "marmelade": 20, "grieß": 12, "semmelbrösel": 8,
}
DEFAULT_EL_GRAMS = 15
FIXED_GRAMS = {"g": 1, "kg": 1000, "ml": 1, "l": 1000, "Prise": 0.5}  # ml as g: close enough for food
COUNTED = ("Stk.", "Bund", "Dose", "Packung")  # need a weight from the product or the estimate


def ingredient_grams(ingredient, product=None, estimate=None):
    """Grams of one recipe ingredient, or None if its amount or a weight for its unit is unknown."""
    amount, unit = ingredient.get("amount"), ingredient.get("unit") or "Stk."  # "2 Eier" without a unit: pieces
    if amount is None:
        return None
    if unit in FIXED_GRAMS:
        return amount * FIXED_GRAMS[unit]
    if unit in ("EL", "TL"):
        per_el = GRAMS_PER_EL.get(name_key(ingredient["name"]), DEFAULT_EL_GRAMS)
        return amount * per_el / (3 if unit == "TL" else 1)
    if product:
        weight = product.get("piece_grams") if unit == "Stk." else product.get("package_grams") if unit in ("Dose", "Packung") else None
        if weight:
            return amount * weight
    weight = ((estimate or {}).get("unit_grams") or {}).get(unit)
    return amount * weight if weight else None


def recipe_nutrition(recipe, products, estimates):
    """Nutrition per serving from the ingredients. products / estimates: casefolded ingredient name ->
    product row / estimate {kcal, protein, carbs, fat, unit_grams}. Returns None if no ingredient could
    be counted, else {kcal, protein, carbs, fat (None if unknown for a counted ingredient), products, estimated,
    missing: [names], without_amount}."""
    total = dict.fromkeys(MACROS, 0.0)
    unknown = set()  # a value missing for a counted ingredient: the sum would be too low, so it's left out
    counted = {"products": 0, "estimated": 0}
    missing, without_amount = [], 0
    for i in recipe["ingredients"]:
        if i.get("amount") is None:  # "Salz nach Belieben": counts as nothing
            without_amount += 1
            continue
        key = name_key(i["name"])
        product, estimate = products.get(key), estimates.get(key)
        values = product if product and product.get("kcal") is not None else estimate if estimate and estimate.get("kcal") is not None else None
        grams = ingredient_grams(i, product, estimate)
        if values is None or grams is None:
            missing.append(i["name"])
            continue
        for k in MACROS:
            if values.get(k) is None:
                unknown.add(k)
            else:
                total[k] += grams * values[k] / 100
        counted["products" if values is product else "estimated"] += 1
    if not any(counted.values()):
        return None
    servings = recipe.get("servings") or 1
    return {**{k: None if k in unknown else round(v / servings) for k, v in total.items()}, **counted, "missing": missing,
            "without_amount": without_amount}
