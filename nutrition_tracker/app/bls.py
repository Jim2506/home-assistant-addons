"""The Bundeslebensmittelschlüssel as a search source (decision 0080): every food of the German food table,
searched here after the own products, before Open Food Facts. Values per 100 g from Max Rubner-Institut (2025):
Bundeslebensmittelschlüssel (BLS), Version 4.0, licence CC BY 4.0; bls.json.gz is written by tools/bls.py.
A food picked from the search becomes a product (source "generic"), like the general foods of foods.json."""
import gzip
import json
import os
import re
import threading

from app.catalog import FOODS, word_forms, word_in

FILE = os.path.join(os.path.dirname(__file__), "bls.json.gz")
KEYS = ("kcal", "protein", "carbs", "fat", "saturated_fat", "sugar", "fiber", "salt")
SHOWN = 10
# A way of cooking in a name: such variants ("Broccoli gekocht", "… tiefgefroren") are shown only when it is typed,
# else one food would fill the list with ten preparations.
PREPARED = re.compile(r"\b(gekocht|gedünstet|gebacken|gegrillt|geschmort|gebraten|frittiert|tiefgefroren|gedämpft|"
                      r"pochiert|gegart|gargezogen|getoastet|überbacken|gratiniert)\b")

_lock = threading.Lock()
_table = None  # [{code, name, key (casefolded name), kcal, ...}], read once
_curated = None  # BLS codes of the general foods: they are products already


def table():
    global _table, _curated
    with _lock:
        if _table is None:
            with gzip.open(FILE, "rt", encoding="utf-8") as f:
                _table = [{"code": r[0], "name": r[1], "key": r[1].casefold(), **dict(zip(KEYS, r[2:], strict=True))} for r in json.load(f)]
            with open(FOODS, encoding="utf-8") as f:
                _curated = {food["bls_code"] for food in json.load(f)}
    return _table


def draft(food):
    """A food as the search shows it and as a product is saved from it."""
    return {"bls_code": food["code"], "name": food["name"], **{k: food[k] for k in KEYS}, "source": "generic"}


def rank(key, word):
    """0: the name starts with the word as a word ("Hühnerei roh" for "hühnerei"); 1: it is a word in the name
    ("Vollmilch, frisch" is not, "Milch fettarm" is); 2: the name starts with it ("Milchschokolade"); 3: else."""
    forms, tokens = word_forms(word), re.findall(r"\w+", key)
    if tokens and tokens[0] in forms:
        return 0
    if any(t in forms for t in tokens):
        return 1
    return 2 if any(key.startswith(f) for f in forms) else 3


def search(text, skip=()):
    """Up to SHOWN foods whose name contains every word (a plural also finds the singular), without the general
    foods and the names in skip (products already here, casefolded) and, unless typed, without cooked variants.
    Names with the first word as a word first (rank), then shorter (plainer) names."""
    words = text.casefold().split()
    if not words:
        return []
    typed = set(PREPARED.findall(" ".join(words)))
    found = [f for f in table() if f["code"] not in _curated and f["key"] not in skip
             and all(word_in(w, f["key"]) for w in words) and set(PREPARED.findall(f["key"])) <= typed]
    found.sort(key=lambda f: (rank(f["key"], words[0]), len(f["name"]), f["key"]))
    return [draft(f) for f in found[:SHOWN]]


def food(code):
    """The draft of one food by its BLS code, None if unknown."""
    hit = next((f for f in table() if f["code"] == code), None)
    return hit and draft(hit)
