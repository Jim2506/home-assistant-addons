"""Open Food Facts and EAN checks: a product draft by barcode or by name (decisions 0034, 0037).

The same file in both add-ons: tests/test_shared.py fails when the copies differ (decision 0049).
"""
import copy
import logging
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import Future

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
# Open Food Facts asks clients to name themselves and say where to reach them.
USER_AGENT = "HomeAssistantMealAddons/1.0 (Essensplaner, Ernaehrungstagebuch; https://github.com/Jim2506/home-assistant-addons)"
KJ_PER_KCAL = 4.184
OFF_UNREACHABLE = "Open Food Facts nicht erreichbar. Bitte später noch einmal versuchen."  # details in the log (SEC-10)
log = logging.getLogger("off")
# What one request here may wait for Open Food Facts in all: lookup and picture, or a search. The app waits longer
# (LOOKUP_MS in product-form.js), and so does the Essensplaner's call to the tracker in between: else they would
# report a missing connection while Open Food Facts is only slow (BUG-078).
OFF_DEADLINE_S = 25
SEARCH_RESULTS = 20

# Open Food Facts allows 15 product reads and 10 searches a minute per client (its API docs; review NT-9). Answers
# are kept for a while, so a product scanned twice or a search repeated is asked once; errors are not kept.
PER_MINUTE = {"lookup": 15, "search": 10}
# Searches the app starts by itself after a pause in typing (decision 0079) stop here, so a few stay for a tap.
AUTO_SEARCHES = 6
CACHE_S = 15 * 60
CACHE_SIZE = 500
_cache = OrderedDict()  # (kind, key) -> (time, answer)
_requests = {kind: deque() for kind in PER_MINUTE}
_lock = threading.Lock()


class Busy(RuntimeError):
    """Too many requests to Open Food Facts in the last minute; the message is German."""


def deadline():
    """When work for Open Food Facts that starts now must be done (time.monotonic)."""
    return time.monotonic() + OFF_DEADLINE_S


def within(until, ask):
    """ask()'s answer, or TimeoutError once until is past. In a thread of its own, because requests' timeout counts
    per address and per read: a slow name lookup or an answer that trickles in would take longer."""
    answer = Future()

    def work():
        try:
            answer.set_result(ask())
        except BaseException as e:  # raised again below, for the caller
            answer.set_exception(e)
    threading.Thread(target=work, daemon=True).start()
    return answer.result(timeout=max(0, until - time.monotonic()))


def cached(kind, key, ask, limit=None):
    """The answer to (kind, key): from the cache while it is fresh, else ask() within the limit per minute
    (limit: a lower one for this call)."""
    now = time.monotonic()
    with _lock:
        hit = _cache.get((kind, key))
        if hit and now - hit[0] < CACHE_S:
            return copy.deepcopy(hit[1])  # callers change drafts
        sent = _requests[kind]
        while sent and now - sent[0] >= 60:
            sent.popleft()
        if len(sent) >= (limit or PER_MINUTE[kind]):
            wait = max(1, round(60 - (now - sent[0])))
            raise Busy(f"Open Food Facts erlaubt nur {PER_MINUTE[kind]} "
                       f"{'Suchen' if kind == 'search' else 'Abfragen'} pro Minute. Bitte in {wait} s noch einmal versuchen.")
        sent.append(now)
    answer = ask()
    with _lock:
        keep(kind, key, answer)
    return copy.deepcopy(answer)


def keep(kind, key, answer):
    """Puts an answer into the cache; the caller holds _lock."""
    _cache[(kind, key)] = (time.monotonic(), answer)
    _cache.move_to_end((kind, key))
    while len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)


def keep_found(drafts):
    """A search's drafts are the answers to looking their products up, too: picking one doesn't ask again (decision
    0106). Not over a product read lately, only over an unknown one."""
    with _lock:
        for draft in drafts:
            hit = _cache.get(("lookup", draft["ean"]))
            if not (hit and hit[1] and time.monotonic() - hit[0] < CACHE_S):
                keep("lookup", draft["ean"], draft)


def forget():
    """Empty the cache and the request counts (tests)."""
    with _lock:
        _cache.clear()
        for sent in _requests.values():
            sent.clear()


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


def text(v, limit=200):
    """A text from outside (Open Food Facts, the model) -> stripped str cut to limit, "" for anything else."""
    return v.strip()[:limit].strip() if isinstance(v, str) else ""


def url(v):
    """A picture address from Open Food Facts: http(s) only, else None."""
    v = text(v, 2000)
    return v if v.startswith(("https://", "http://")) else None


def nutrients_of(values):
    """{kcal, protein, ...} with each value checked; missing or implausible ones become None."""
    return {k: number(values.get(k), NUTRIENT_LIMITS.get(k, 100)) for k in NUTRIENTS}


def off_draft(ean, product):
    """Open Food Facts product JSON -> a product draft (not saved). Every field is checked: texts are cut
    to the models' 200 characters, numbers out of range become None, other types are dropped."""
    product = product if isinstance(product, dict) else {}
    nutriments = product.get("nutriments") if isinstance(product.get("nutriments"), dict) else {}
    values = {k: nutriments.get(key) for k, key in OFF_KEYS.items()}
    if values["kcal"] is None and nutriments.get("energy-kj_100g") is not None:  # some only state kJ
        kj = number(nutriments["energy-kj_100g"], 5000)
        values["kcal"] = round(kj / KJ_PER_KCAL) if kj is not None else None
    unit = (text(product.get("product_quantity_unit")) or "g").lower()
    package = number(product.get("product_quantity"), 100000) if unit in ("g", "ml") else None
    serving = number(product.get("serving_quantity"), 10000)
    serving_name = text(product.get("serving_size"))
    return {
        "ean": ean,
        "name": text(product.get("product_name_de")) or text(product.get("product_name")),
        "brand": text(text(product.get("brands"), 10000).split(",")[0]) or None,
        "quantity": text(product.get("quantity")) or None,
        "package_grams": package or None,
        "piece_grams": None,
        "portions": [{"name": serving_name, "grams": serving}] if serving and serving_name else [],
        "image_url": url(product.get("image_front_url")) or url(product.get("image_url")),
        "thumb_url": url(product.get("image_front_small_url")) or url(product.get("image_front_url")),
        "source": "openfoodfacts",
        **nutrients_of(values),
    }


def photo_draft(answer):
    """The model's reading of package photos -> a product draft (not saved), or None if it found no product.
    Checked like off_draft: the model's answer is outside input too."""
    answer = answer if isinstance(answer, dict) else {}
    name = text(answer.get("name"))
    if answer.get("found") is not True or not name:
        return None
    return {"ean": None, "name": name, "brand": text(answer.get("brand")) or None, "quantity": text(answer.get("quantity")) or None,
            "package_grams": number(answer.get("package_grams"), 100000) or None, "piece_grams": None,
            "portions": [], "image_url": None, "source": "photo", **nutrients_of(answer)}


def lookup_off(ean, get=None):
    """Product draft from Open Food Facts, or None if it doesn't know the EAN (cached, limited: see cached)."""
    return cached("lookup", ean, lambda: ask_lookup(ean, get or requests.get))


def ask_lookup(ean, get):
    try:
        r = within(deadline(), lambda: get(OFF_URL.format(ean), params={"fields": OFF_FIELDS},
                                           headers={"User-Agent": USER_AGENT}, timeout=15))
        if r.status_code == 404:
            return None
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, TimeoutError, ValueError) as e:
        log.warning("Open Food Facts: %r", e)
        raise RuntimeError(OFF_UNREACHABLE) from e
    if not isinstance(data, dict) or data.get("status") != 1 or not isinstance(data.get("product"), dict):
        return None
    return off_draft(ean, data["product"])


def search_off(text, get=None, auto=False):
    """Product drafts from Open Food Facts whose name matches text, German products first (cached, limited:
    see cached; auto: a search the app started by itself, within AUTO_SEARCHES). Only products with a valid
    EAN, a name and kcal: the others can't be entered sensibly. lookup_off knows them for a while then."""
    def ask():
        drafts = ask_search(text, get or requests.get)
        keep_found(drafts)
        return drafts
    return cached("search", " ".join(text.casefold().split()), ask, AUTO_SEARCHES if auto else None)


def ask_search(text, get):
    params = {"search_terms": text, "search_simple": 1, "action": "process", "json": 1, "page_size": 40,
              "fields": OFF_FIELDS, "tagtype_0": "countries", "tag_contains_0": "contains", "tag_0": "germany", "lc": "de"}
    try:
        r = within(deadline(), lambda: get(OFF_SEARCH_URL, params=params, headers={"User-Agent": USER_AGENT}, timeout=20))
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, TimeoutError, ValueError) as e:
        log.warning("Open Food Facts: %r", e)
        raise RuntimeError(OFF_UNREACHABLE) from e
    found = data.get("products") if isinstance(data, dict) else None
    drafts, seen = [], set()
    for p in found if isinstance(found, list) else []:
        code = str(p.get("code") or "") if isinstance(p, dict) else ""
        if not valid_ean(code) or code in seen:
            continue
        d = off_draft(code, p)
        if d["name"] and d["kcal"] is not None:
            seen.add(code)
            drafts.append(d)
        if len(drafts) == SEARCH_RESULTS:
            break
    return drafts
