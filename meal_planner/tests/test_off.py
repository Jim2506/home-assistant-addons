"""Outside input from Open Food Facts and the model's photo readings (app/off.py, review ARCH-4 and TEST-3):
broken shapes are repaired into drafts the models accept, or refused. The same file in both add-ons
(tests/test_shared.py)."""
import re
import time
import types
from pathlib import Path

import pytest

from app import models, off

EAN = "4006040000006"
GOOD = {"product_name": "Skyr", "brands": "Arla, Arla Foods", "quantity": "450 g", "product_quantity": 450,
        "product_quantity_unit": "g", "serving_size": "150 g", "serving_quantity": 150,
        "image_front_url": "https://images.openfoodfacts.org/skyr.jpg",
        "nutriments": {"energy-kcal_100g": 63, "proteins_100g": 11, "carbohydrates_100g": 4, "fat_100g": 0.2}}
LONG = "x" * 5000

# Broken shapes: wrong types, numbers as strings, missing and extra keys, very long texts, odd addresses.
BROKEN = [
    {},
    {"product_name": None},
    {"product_name": 123, "product_name_de": ["Skyr"]},
    {"product_name": LONG, "brands": LONG, "quantity": LONG, "serving_size": LONG, "serving_quantity": 30},
    {"brands": ["Arla"], "quantity": {"g": 450}, "serving_size": {"x": 1}, "serving_quantity": "30"},
    {"nutriments": ["kcal", 63]},
    {"nutriments": {"energy-kcal_100g": "63,5", "proteins_100g": "elf", "fat_100g": -3, "salt_100g": 1e9}},
    {"nutriments": {"energy-kj_100g": "abc"}},
    {"nutriments": {"energy-kj_100g": "1046"}},
    {"product_quantity": "viel", "product_quantity_unit": 5},
    {"product_quantity": 0, "serving_quantity": 0, "serving_size": "0 g"},
    {"product_quantity": -450, "serving_quantity": 1e9, "serving_size": "riesig"},
    {"image_front_url": "javascript:alert(1)", "image_url": 42, "image_front_small_url": ["x"]},
    {"unknown": {"nested": [1, 2]}, "code": None},
]


def check(draft):
    """The draft has the shape the app relies on, and the product model accepts it (once it has a name)."""
    assert isinstance(draft["name"], str) and len(draft["name"]) <= 200
    for k in ("brand", "quantity"):
        assert draft[k] is None or (isinstance(draft[k], str) and 0 < len(draft[k]) <= 200)
    for k in off.NUTRIENTS:
        assert draft[k] is None or 0 <= draft[k] <= off.NUTRIENT_LIMITS.get(k, 100)
    assert draft["package_grams"] is None or 0 < draft["package_grams"] <= 100000
    assert all(isinstance(p["name"], str) and 0 < len(p["name"]) <= 200 and 0 < p["grams"] <= 10000 for p in draft["portions"])
    for k in ("image_url", "thumb_url"):
        assert draft.get(k) is None or draft[k].startswith(("https://", "http://"))
    if draft["name"]:
        models.ProductIn(**{k: v for k, v in draft.items() if k != "thumb_url"})


@pytest.mark.parametrize("broken", BROKEN)
def test_a_broken_product_becomes_a_usable_draft(broken):
    check(off.off_draft(EAN, {**GOOD, **broken}))
    check(off.off_draft(EAN, broken))


def test_the_repairs():
    d = off.off_draft(EAN, {**GOOD, "product_name": LONG, "brands": ["Arla"], "serving_quantity": "30",
                            "nutriments": {"energy-kcal_100g": "63,5", "proteins_100g": "elf", "fat_100g": -3}})
    assert (d["name"], d["brand"], d["portions"]) == ("x" * 200, None, [{"name": "150 g", "grams": 30}])
    assert (d["kcal"], d["protein"], d["fat"]) == (63.5, None, None)
    assert off.off_draft(EAN, {"nutriments": {"energy-kj_100g": "1046"}})["kcal"] == 250


@pytest.mark.parametrize("product", [None, "Skyr", 42, ["Skyr"]])
def test_a_product_that_is_not_an_object_gives_an_empty_draft(product):
    d = off.off_draft(EAN, product)
    assert d["name"] == "" and d["kcal"] is None


def answer(data, status=200):
    return types.SimpleNamespace(status_code=status, json=lambda: data, raise_for_status=lambda: None)


@pytest.mark.parametrize("data", [[], "x", None, {"status": 1}, {"status": 1, "product": []}, {"status": "1", "product": GOOD}])
def test_an_odd_lookup_answer_means_unknown(data):
    assert off.lookup_off(EAN, get=lambda *a, **k: answer(data)) is None


@pytest.mark.parametrize("data", [[], "x", {"products": {"code": EAN}}, {"products": "x"},
                                  {"products": [None, 1, "x", [], {"code": 4006040000006}, {"code": EAN, "product_name": None}]}])
def test_odd_search_answers_give_no_drafts(data):
    assert off.search_off("Skyr", get=lambda *a, **k: answer(data)) == []


def test_search_keeps_the_good_ones_among_broken_ones():
    data = {"products": [None, {"code": EAN, "product_name": LONG, "nutriments": {"energy-kcal_100g": "63"}}, "x"]}
    [d] = off.search_off("Skyr", get=lambda *a, **k: answer(data))
    assert (d["name"], d["kcal"]) == ("x" * 200, 63)


# --- The model's reading of package photos -------------------------------------------------------

@pytest.mark.parametrize("reading", [None, [], "Skyr", {}, {"found": False, "name": "Skyr"}, {"found": "yes", "name": "Skyr"},
                                     {"found": True, "name": None}, {"found": True, "name": "   "}, {"found": True, "name": ["Skyr"]}])
def test_a_reading_without_a_product_gives_no_draft(reading):
    assert off.photo_draft(reading) is None


@pytest.mark.parametrize("reading", [
    {"found": True, "name": "Skyr", "brand": "Arla", "quantity": "450 g", "package_grams": 450, "kcal": 63},
    {"found": True, "name": LONG, "brand": LONG, "quantity": LONG, "package_grams": "viel", "kcal": "63,5", "protein": "elf"},
    {"found": True, "name": "Skyr", "brand": 5, "quantity": ["450 g"], "package_grams": -1, "kcal": 5000, "fat": -2, "extra": {}},
])
def test_a_reading_becomes_a_usable_draft(reading):
    d = off.photo_draft(reading)
    check(d)
    assert d["source"] == "photo" and d["ean"] is None


# --- Asking Open Food Facts: a cache and its limits per minute (review NT-9) ---------------------------------

def counting(data, status=200):
    """A get that answers data and counts its calls (with what it sent)."""
    calls = []

    def get(url, **k):
        calls.append(k)
        return answer(data, status)
    return get, calls


def test_a_product_asked_twice_is_fetched_once():
    get, calls = counting({"status": 1, "product": GOOD})
    first = off.lookup_off(EAN, get=get)
    first["name"] = "geändert"  # a caller changing its draft doesn't change the kept answer
    assert off.lookup_off(EAN, get=get)["name"] == "Skyr"
    assert off.lookup_off(EAN, get=get) is not None and len(calls) == 1
    assert "github.com" in calls[0]["headers"]["User-Agent"]  # Open Food Facts asks for a way to reach us


def test_an_unknown_product_is_kept_too_but_not_an_error():
    get, calls = counting({}, status=404)
    assert off.lookup_off(EAN, get=get) is None and off.lookup_off(EAN, get=get) is None
    assert len(calls) == 1

    def down(*a, **k):
        calls.append(k)
        raise off.requests.ConnectionError("HTTPSConnectionPool(host='world.openfoodfacts.org'): down")
    for _ in range(2):
        with pytest.raises(RuntimeError) as e:
            off.lookup_off("4006040000013", get=down)
        assert str(e.value) == off.OFF_UNREACHABLE  # requests' text only in the log (review SEC-10)
    assert len(calls) == 3  # asked again: it may be back


def test_the_same_search_in_other_spelling_is_one_search():
    get, calls = counting({"products": []})
    for text in ("Skyr Natur", "skyr  natur", " SKYR natur "):
        assert off.search_off(text, get=get) == []
    assert len(calls) == 1


def test_searches_are_limited_per_minute(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(off.time, "monotonic", lambda: now[0])
    get, calls = counting({"products": []})
    for n in range(off.PER_MINUTE["search"]):
        off.search_off(f"Suche {n}", get=get)
    with pytest.raises(off.Busy, match="10 Suchen pro Minute. Bitte in 60 s"):
        off.search_off("eine zu viel", get=get)
    off.search_off("Suche 3", get=get)  # kept answers don't count
    off.lookup_off(EAN, get=counting({"status": 1, "product": GOOD})[0])  # product reads have their own limit
    now[0] += 60
    off.search_off("eine zu viel", get=get)
    assert len(calls) == off.PER_MINUTE["search"] + 1


def test_searches_the_app_starts_leave_some_for_a_tap(monkeypatch):
    """Decision 0079: automatic searches stop at AUTO_SEARCHES a minute; a tapped one may still go."""
    get, calls = counting({"products": []})
    for n in range(off.AUTO_SEARCHES):
        off.search_off(f"Suche {n}", get=get, auto=True)
    with pytest.raises(off.Busy):
        off.search_off("noch eine", get=get, auto=True)
    off.search_off("Suche 2", get=get, auto=True)  # kept answers still come
    off.search_off("noch eine", get=get)
    assert len(calls) == off.AUTO_SEARCHES + 1 and off.PER_MINUTE == {"lookup": 15, "search": 10}


def test_kept_answers_expire(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(off.time, "monotonic", lambda: now[0])
    get, calls = counting({"status": 1, "product": GOOD})
    off.lookup_off(EAN, get=get)
    now[0] += off.CACHE_S
    off.lookup_off(EAN, get=get)
    assert len(calls) == 2


def test_the_cache_keeps_only_the_latest(monkeypatch):
    monkeypatch.setattr(off, "CACHE_SIZE", 2)
    monkeypatch.setitem(off.PER_MINUTE, "search", 100)
    get, calls = counting({"products": []})
    for text in ("eins", "zwei", "drei", "eins"):
        off.search_off(text, get=get)
    assert len(calls) == 4 and len(off._cache) == 2


# --- One deadline for the whole work, below the app's wait (BUG-078) -----------------------------------------

@pytest.mark.parametrize("ask", [lambda get: off.lookup_off(EAN, get=get), lambda get: off.search_off("Skyr", get=get)])
def test_an_answer_that_misses_the_deadline_counts_as_unreachable(monkeypatch, ask):
    """requests' timeout counts per read and per address: only the deadline ends the wait for certain."""
    monkeypatch.setattr(off, "OFF_DEADLINE_S", 0.2, raising=False)

    def slow(*a, **k):
        time.sleep(1.5)
        return answer({"status": 1, "product": GOOD, "products": []})
    started = time.monotonic()
    with pytest.raises(RuntimeError, match="Open Food Facts nicht erreichbar"):
        ask(slow)
    assert time.monotonic() - started < 1


def test_the_app_waits_longer_than_the_servers_deadline():
    """Else it says "Keine Verbindung zu Home Assistant" while the server still works; 15 s: a busy database."""
    js = (Path(off.__file__).parent / "static/js/product-form.js").read_text(encoding="utf-8")
    assert int(re.search(r"LOOKUP_MS = (\d+);", js)[1]) >= (off.OFF_DEADLINE_S + 15) * 1000


# --- A search's products are kept for the pick (feature 0007) --------------------------------------------------

def test_a_product_the_search_listed_is_not_read_again():
    """AC-1: the pick gets the draft the search listed, the same as a product read would give."""
    listed, reads = counting({"products": [{"code": EAN, **GOOD}, {"code": "40084060", **GOOD, "product_name": "Quark"}]})
    read, asked = counting({"status": 1, "product": GOOD})
    drafts = off.search_off("Skyr", get=listed)
    assert [d["name"] for d in drafts] == ["Skyr", "Quark"] and len(reads) == 1
    drafts[0]["name"] = "geändert"  # a caller changing its draft doesn't change the kept one
    assert off.lookup_off(EAN, get=read) == off.off_draft(EAN, GOOD)
    assert off.lookup_off("40084060", get=read)["name"] == "Quark"
    assert asked == []


def test_a_search_replaces_only_an_unknown_product():
    """AC-1: a product just read stays as it was read; one that was unknown is known once a search lists it."""
    off.lookup_off(EAN, get=counting({"status": 1, "product": {**GOOD, "product_name": "Skyr gelesen"}})[0])
    assert off.lookup_off("40084060", get=counting({}, status=404)[0]) is None
    off.search_off("Skyr", get=counting({"products": [{"code": EAN, **GOOD}, {"code": "40084060", **GOOD}]})[0])
    read, asked = counting({"status": 1, "product": GOOD})
    assert off.lookup_off(EAN, get=read)["name"] == "Skyr gelesen"
    assert off.lookup_off("40084060", get=read) == off.off_draft("40084060", GOOD)
    assert asked == []


def test_a_searchs_products_are_kept_as_long_as_the_search(monkeypatch):
    """AC-2: 15 minutes from Open Food Facts' answer; the same search from the cache doesn't prolong it."""
    now = [1000.0]
    monkeypatch.setattr(off.time, "monotonic", lambda: now[0])
    search, _ = counting({"products": [{"code": EAN, **GOOD}]})
    read, asked = counting({"status": 1, "product": {**GOOD, "product_name": "Skyr neu"}})
    off.search_off("Skyr", get=search)
    now[0] += off.CACHE_S - 1
    off.search_off("Skyr", get=search)
    now[0] += 1
    assert off.lookup_off(EAN, get=read)["name"] == "Skyr neu" and len(asked) == 1
