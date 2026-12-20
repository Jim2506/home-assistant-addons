"""Products: EAN check, Open Food Facts lookup by barcode and by name, values of an amount.

Started as a copy of the Essensplaner's products (decision 0034); the tracker owns the products
from now on (decision 0037).
"""
import requests

# Per 100 g (or 100 ml), as on the EU nutrition table.
MACROS = ("kcal", "protein", "carbs", "fat")
NUTRIENTS = (*MACROS, "saturated_fat", "sugar", "fiber", "salt")
NUTRIENT_LIMITS = {"kcal": 1000}  # per 100 g; everything else is grams, at most 100

OFF_URL = "https://world.openfoodfacts.org/api/v2/product/{}.json"
OFF_SEARCH_URL = "https://world.openfoodfacts.org/cgi/search.pl"
OFF_FIELDS = ("code,product_name,product_name_de,brands,quantity,product_quantity,product_quantity_unit,"
              "serving_size,serving_quantity,image_front_url,image_url,image_front_small_url,nutriments")
OFF_KEYS = {"kcal": "energy-kcal_100g", "protein": "proteins_100g", "carbs": "carbohydrates_100g", "fat": "fat_100g",
            "saturated_fat": "saturated-fat_100g", "sugar": "sugars_100g", "fiber": "fiber_100g", "salt": "salt_100g"}
USER_AGENT = "Ernaehrungstagebuch/1.0 (Home Assistant add-on)"  # Open Food Facts asks clients to name themselves
KJ_PER_KCAL = 4.184
SEARCH_RESULTS = 20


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
        "portions": [{"name": product["serving_size"].strip()[:200], "grams": serving}] if serving and product.get("serving_size") else [],
        "image_url": product.get("image_front_url") or product.get("image_url"),
        "thumb_url": product.get("image_front_small_url") or product.get("image_front_url"),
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


def search_off(text, get=None):
    """Product drafts from Open Food Facts whose name matches text, German products first.
    Only products with a valid EAN, a name and kcal: the others can't be entered sensibly."""
    get = get or requests.get
    params = {"search_terms": text, "search_simple": 1, "action": "process", "json": 1, "page_size": 40,
              "fields": OFF_FIELDS, "tagtype_0": "countries", "tag_contains_0": "contains", "tag_0": "germany", "lc": "de"}
    try:
        r = get(OFF_SEARCH_URL, params=params, headers={"User-Agent": USER_AGENT}, timeout=20)
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise RuntimeError(f"Open Food Facts nicht erreichbar: {e}") from e
    drafts, seen = [], set()
    for p in data.get("products") or []:
        code = str(p.get("code") or "")
        if not valid_ean(code) or code in seen:
            continue
        d = off_draft(code, p)
        if d["name"] and d["kcal"] is not None:
            seen.add(code)
            drafts.append(d)
        if len(drafts) == SEARCH_RESULTS:
            break
    return drafts


def unit_grams(product, unit, portion=None):
    """Grams of one unit of a product: g/ml = 1, a named portion, a piece or the package; None if unknown."""
    if unit in ("g", "ml"):
        return 1
    if unit == "portion":
        return next((p["grams"] for p in product.get("portions") or [] if p["name"] == portion), None)
    if unit == "piece":
        return product.get("piece_grams")
    if unit == "package":
        return product.get("package_grams")
    return None


def values_of(per100, grams):
    """Nutrients of grams of something with per100 values; a value unknown per 100 g stays None."""
    return {k: None if per100.get(k) is None else round(per100[k] * grams / 100, 1) for k in NUTRIENTS}
