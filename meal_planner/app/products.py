"""Products and recipe nutrition from ingredients (decision 0034, .docs/nutrition-tracking.md).

Pure logic plus the Open Food Facts lookup: EAN check digits, a product draft from Open Food Facts,
grams of a recipe ingredient and the nutrition per serving of a recipe, calculated from the products
linked to its ingredients or, for the others, from generic estimates per ingredient name.
"""
import requests

# Per 100 g, as on the EU nutrition table. Estimates and recipe totals use the first four.
MACROS = ("kcal", "protein", "carbs", "fat")
NUTRIENTS = (*MACROS, "saturated_fat", "sugar", "fiber", "salt")
NUTRIENT_LIMITS = {"kcal": 1000}  # per 100 g; everything else is grams, at most 100

OFF_URL = "https://world.openfoodfacts.org/api/v2/product/{}.json"
OFF_FIELDS = ("code,product_name,product_name_de,brands,quantity,product_quantity,product_quantity_unit,"
              "serving_size,serving_quantity,image_front_url,image_url,nutriments")
OFF_KEYS = {"kcal": "energy-kcal_100g", "protein": "proteins_100g", "carbs": "carbohydrates_100g", "fat": "fat_100g",
            "saturated_fat": "saturated-fat_100g", "sugar": "sugars_100g", "fiber": "fiber_100g", "salt": "salt_100g"}
USER_AGENT = "Essensplaner/1.0 (Home Assistant add-on)"  # Open Food Facts asks clients to name themselves
KJ_PER_KCAL = 4.184


def valid_ean(code):
    """EAN-8, UPC-A (12), EAN-13 or GTIN-14 with a correct check digit."""
    if not (isinstance(code, str) and code.isdigit() and len(code) in (8, 12, 13, 14)):
        return False
    *body, check = map(int, code)
    total = sum(d * (3 if n % 2 == 0 else 1) for n, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def number(v, limit):
    """A value from outside (Open Food Facts, the model, a form) -> float rounded to 0.1, or None."""
    if isinstance(v, str):
        v = v.replace(",", ".").strip()
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(x, 1) if 0 <= x <= limit else None


def nutrients_of(values):
    """{kcal, protein, ...} with each value checked; missing or implausible ones become None."""
    return {k: number(values.get(k), NUTRIENT_LIMITS.get(k, 100)) for k in NUTRIENTS}


def off_draft(ean, product):
    """Open Food Facts product JSON -> a product draft (not saved)."""
    nutriments = product.get("nutriments") or {}
    values = {k: nutriments.get(key) for k, key in OFF_KEYS.items()}
    if values["kcal"] is None and nutriments.get("energy-kj_100g") is not None:  # some only state kJ
        kj = number(nutriments["energy-kj_100g"], 5000)
        values["kcal"] = round(kj / KJ_PER_KCAL) if kj is not None else None
    unit = (product.get("product_quantity_unit") or "g").lower()
    package = number(product.get("product_quantity"), 100000) if unit in ("g", "ml") else None
    serving = number(product.get("serving_quantity"), 10000)
    return {
        "ean": ean,
        "name": (product.get("product_name_de") or product.get("product_name") or "").strip(),
        "brand": ((product.get("brands") or "").split(",")[0]).strip() or None,
        "quantity": (product.get("quantity") or "").strip() or None,
        "package_grams": package,
        "piece_grams": None,
        "portions": [{"name": product["serving_size"].strip(), "grams": serving}] if serving and product.get("serving_size") else [],
        "image_url": product.get("image_front_url") or product.get("image_url"),
        "source": "openfoodfacts",
        **nutrients_of(values),
    }


def lookup_off(ean, get=None):
    """Product draft from Open Food Facts, or None if it doesn't know the EAN."""
    get = get or requests.get
    try:
        r = get(OFF_URL.format(ean), params={"fields": OFF_FIELDS}, headers={"User-Agent": USER_AGENT}, timeout=15)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise RuntimeError(f"Open Food Facts nicht erreichbar: {e}") from e
    if data.get("status") != 1 or not data.get("product"):
        return None
    return off_draft(ean, data["product"])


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
        per_el = GRAMS_PER_EL.get(ingredient["name"].strip().casefold(), DEFAULT_EL_GRAMS)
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
        key = i["name"].strip().casefold()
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
