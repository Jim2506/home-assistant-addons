"""Products: values of an amount; Open Food Facts and EAN checks are in off.py (shared, decision 0049).

Started as a copy of the Essensplaner's products (decision 0034); the tracker owns the products
from now on (decision 0037).
"""
import math

import requests  # noqa: F401  (tests stub products.requests.get)

from app.off import (  # noqa: F401  (used as products.*)
    KJ_PER_KCAL, MACROS, NUTRIENT_LIMITS, NUTRIENTS, OFF_FIELDS, OFF_KEYS, OFF_SEARCH_URL, OFF_URL, SEARCH_RESULTS, USER_AGENT,
    Busy, lookup_off, nutrients_of, number, off_draft, photo_draft, search_off, text, valid_ean,
)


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


def whole(v):
    """A whole number as the app rounds it, like JavaScript's Math.round: halves up (round() takes the even one; BUG-128)."""
    n = math.floor(v)
    return n + (v - n >= 0.5)


def tenths(v):
    """Rounded to tenths as the app does (r1 in store.js), for every number the app computes too: round(v, 1) gives
    370.4 for 370.45, and the day changed by 1 kcal once the entry was sent (BUG-150)."""
    return whole(v * 10) / 10


def values_of(per100, grams):
    """Nutrients of grams of something with per100 values; a value unknown per 100 g stays None."""
    return {k: None if per100.get(k) is None else tenths(per100[k] * grams / 100) for k in NUTRIENTS}
