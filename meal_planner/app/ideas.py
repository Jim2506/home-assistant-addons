"""What to cook (decisions 0028, 0064): the suggestion ranking, recipes for what is at home, a week
filled with variety in one tap, and one entry swapped for the next suggestion. Suggestions, the filled
week and swaps leave out recipes that are out of season on their day (decision 0078).

No Claude call anywhere: ingredient names are unified at import (decision 0015) and compared with
the rules of the ingredients page (similar.py), so "Tomaten" finds "Kirschtomaten" and "Möhre"
finds "Karotten".
"""
import json
import re
from datetime import date, timedelta

from app import similar
from app.db import run
from app.household import default_servings, household
from app.names import name_key
from app.plan import NEVER_COOKED_DAYS, RECENT_DAYS, insert_plan
from app.shopping import excluded_json, pantry_names, rebuild_list

PUBLIC = ("id", "title", "thumbnail", "rating", "collection", "servings", "last_cooked")
SPICES = "Gewürze, Öle & Soßen"  # counted as at home, like the pantry staples
HAVE_LIMIT = 12

# The main ingredient of a recipe decides the variety of a filled week: meat or fish if there is
# some, else the pasta, rice or grain, else the heaviest dairy or vegetable item.
FIRST, SECOND = ("Fleisch & Fisch",), ("Nudeln, Reis & Getreide",)
REST = ("Milch, Käse & Eier", "Obst & Gemüse")
GRAMS = {"g": 1, "kg": 1000, "ml": 1, "l": 1000, "Stk.": 100, "Dose": 400, "Packung": 250, "Bund": 50}
# Kinds that count as one main ingredient: not spaghetti on Monday and penne on Tuesday.
KINDS = (
    ("nudeln", ("nudel", "pasta", "spaghetti", "penne", "fusilli", "tagliatelle", "linguine", "farfalle", "rigatoni",
                "lasagne", "makkaroni", "maccheroni", "tortellini", "ravioli", "gnocchi", "spätzle", "orzo")),
    ("reis", ("reis", "risotto")),
    ("kartoffeln", ("kartoffel",)),
    ("geflügel", ("hähnchen", "huhn", "hühner", "pute", "chicken")),
    ("hack", ("hack",)),
)


# Meteorological seasons, as the model is told (importer.SEASONS): December to February is winter.
MONTH_SEASONS = ("Winter",) * 2 + ("Frühling",) * 3 + ("Sommer",) * 3 + ("Herbst",) * 3 + ("Winter",)


def season_of(day):
    return MONTH_SEASONS[day.month - 1]


def in_season(r, day):
    """The recipe fits the season of this day; not determined yet (None) or none given ([]): always."""
    seasons = json.loads(r["seasons"] or "null") if isinstance(r["seasons"], str) or r["seasons"] is None else r["seasons"]
    return not seasons or season_of(day) in seasons


def main_key(ingredients):
    """The recipe's main ingredient as a comparable key, or None if no ingredient has a category."""
    for group in (FIRST, SECOND, REST):
        items = [i for i in ingredients if i.get("category") in group and (i.get("name") or "").strip()]
        if items:
            main = max(items, key=lambda i: (i.get("amount") or 0) * GRAMS.get(i.get("unit"), 0))
            name = name_key(main["name"])
            return next((kind for kind, words in KINDS if any(w in name for w in words)), similar.stem(name))
    return None


def candidates(c, start, days, today=None):
    """Every recipe, best first: well rated and not cooked for a while (unrated counts as 3 stars).
    planned: in [start, start + days); recent: cooked in the last RECENT_DAYS."""
    today = today or date.today()
    rows = run(c,
               "SELECT r.id,r.title,r.thumbnail,r.rating,r.collection,r.also_in,r.servings,r.tags,r.ingredients,r.seasons,"
               "(SELECT MAX(p.day) FROM plan p WHERE p.recipe_id=r.id AND p.day<=?) last_cooked,"
               "EXISTS(SELECT 1 FROM plan p WHERE p.recipe_id=r.id AND p.day>=? AND p.day<?) planned FROM recipes r",
               today.isoformat(), start.isoformat(), (start + timedelta(days=days)).isoformat())
    for r in rows:
        since = (today - date.fromisoformat(r["last_cooked"])).days if r["last_cooked"] else NEVER_COOKED_DAYS
        r["score"] = (r["rating"] or 3) * 10 + min(since, 90) / 3
        r["recent"] = since < RECENT_DAYS
        r["ingredients"] = json.loads(r["ingredients"] or "[]")
    rows.sort(key=lambda r: (-r["score"], -r["id"]))
    return rows


def suggestions(c, start, days, tag=None, today=None):
    """"Was kochen wir?" (decision 0028): not planned in the range, not cooked recently, in season at the
    range's first day from today on (decision 0078); tag narrows."""
    first = max(start, today or date.today())
    fresh = [r for r in candidates(c, start, days, today) if not r["planned"] and not r["recent"] and in_season(r, first)]
    if tag:
        fresh = [r for r in fresh if tag.casefold() in (t.casefold() for t in json.loads(r["tags"] or "[]"))]
    return fresh


def public(r, **extra):
    return {k: r[k] for k in PUBLIC} | extra


# --- "Was kann ich damit kochen?" -------------------------------------------------------------------

def forms(a, b):
    return a == b or any(a + s == b or b + s == a for s in similar.SUFFIXES)


def same_food(have, name):
    """An entered food is this ingredient: the same name, singular or plural ("Ei" / "Eier"), a synonym
    ("Möhre" / "Karotten"), a word of it ("Feta" / "Feta light") or the end of a compound ("Tomaten" /
    "Kirschtomaten"; at least four letters, so "Ei" doesn't find "Brei")."""
    h, n = name_key(have), name_key(name)
    if not h or not n:
        return False
    stem = similar.stem(h)
    if forms(h, n) or stem == similar.stem(n):
        return True
    if (group := similar.synonym_group(h)) is not None and group == similar.synonym_group(n):
        return True
    for word in filter(None, re.split(r"[\s\-/(),]+", n)):
        compound_end = (len(h) >= 4 and word.endswith(h)) or (len(stem) >= 4 and similar.stem(word).endswith(stem))
        if forms(h, word) or stem == similar.stem(word) or compound_end:
            return True
        if (group := similar.synonym_group(h)) is not None and group == similar.synonym_group(word):
            return True
    return False


def with_what(c, have, today=None):
    """Recipes that use what is at home, most of it first, then those that need the least else; among
    equals the suggestion ranking. missing: what they need besides, without pantry staples and spices."""
    have = list(dict.fromkeys(h.strip() for h in have if h.strip()))
    staples = set(pantry_names(c))
    found = []
    for r in candidates(c, today or date.today(), 1, today):
        ings = [i for i in r["ingredients"] if (i.get("name") or "").strip()]
        uses = [h for h in have if any(same_food(h, i["name"]) for i in ings)]
        if not uses:
            continue
        missing = list(dict.fromkeys(
            i["name"].strip() for i in ings
            if not any(same_food(h, i["name"]) for h in have) and name_key(i["name"]) not in staples
            and i.get("category") != SPICES))
        found.append((r, uses, missing))
    found.sort(key=lambda f: (-len(f[1]), len(f[2]), -f[0]["score"], -f[0]["id"]))
    return [public(r, uses=uses, missing=missing) for r, uses, missing in found[:HAVE_LIMIT]]


# --- A week in one tap ------------------------------------------------------------------------------

FILL_KEY = "fill_week"  # settings: the choices of the last "Woche füllen" (decision 0073)
FILL_DEFAULTS = {"collections": [], "meal": None}


def stored_fill_options(c):
    rows = run(c, "SELECT value FROM settings WHERE key=?", FILL_KEY)
    stored = json.loads(rows[0]["value"]) if rows else {}
    return {k: stored.get(k, v) for k, v in FILL_DEFAULTS.items()}  # servings went to the household (0074)


def fill_options(c):
    """The choices of the last fill, shared by every phone; collections that are gone are left out."""
    options = stored_fill_options(c)
    names = {name_key(r["name"]): r["name"] for r in run(c, "SELECT name FROM collections")}
    options["collections"] = [names[k] for k in dict.fromkeys(map(name_key, options["collections"])) if k in names]
    return options


def store_fill_options(c, collections, meal):
    run(c, "INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", FILL_KEY,
        json.dumps({"collections": collections, "meal": meal}, ensure_ascii=False))


def rename_in_fill_options(c, old, new):
    """A renamed collection stays chosen for "Woche füllen"."""
    options = stored_fill_options(c)
    if any(name_key(n) == name_key(old) for n in options["collections"]):
        store_fill_options(c, [new if name_key(n) == name_key(old) else n for n in options["collections"]], options["meal"])


def in_collections(r, keys):
    """The recipe is in one of these collections (its own or one it is also in); no keys: in any."""
    if not keys:
        return True
    return any(name_key(n) in keys for n in [r["collection"] or "", *json.loads(r["also_in"] or "[]")])


def week_keys(c, start, end, without=None):
    """Main ingredients of the recipes planned in [start, end), except plan entry `without` and its leftovers."""
    rows = run(c, "SELECT r.ingredients FROM plan p JOIN recipes r ON r.id=p.recipe_id WHERE p.day>=? AND p.day<? "
                  "AND (? IS NULL OR (p.id<>? AND coalesce(p.leftover_of,0)<>?))",
               start.isoformat(), end.isoformat(), without, without, without)
    return {main_key(json.loads(r["ingredients"] or "[]")) for r in rows} - {None}


LEFTOVER_DAYS = 3  # leftovers of a fill are eaten at most this many days after their cook day (feature 0002)


def fill_week(c, start, days=7, today=None, collections=(), meal=None, servings=None):
    """Plan a recipe on every free day of [start, start + days) from today on: the suggestions in their
    order, skipping a recipe whose main ingredient the week already has. A day stays empty when no
    suggestion fits; a recipe out of season on that day doesn't (decision 0078). collections: only recipes
    from these (none: all). meal: the slot of the new entries; a day is free when it has no entry for that
    slot and none without a slot (no meal: nothing at all). servings: for every new entry (none: the
    recipe's, decision 0078).
    With a household size, what a cooked recipe gives beyond the household goes into a pool; once the pool
    holds a meal for the household, the next free day is a Reste-Tag instead: leftover entries of the
    cook days, oldest first, at most LEFTOVER_DAYS after them (feature 0002). Only the fill's own cook
    days count.
    Returns the new plan entry ids (cook entries first, then leftover entries), the number of recipes
    cooked, the days left empty and the number of Reste-Tage."""
    today = today or date.today()
    end = start + timedelta(days=days)
    taken = {r["day"] for r in run(c, "SELECT DISTINCT day FROM plan WHERE day>=? AND day<? AND (? IS NULL OR meal IS NULL OR meal=?)",
                                   start.isoformat(), end.isoformat(), meal, meal)}
    keys = week_keys(c, start, end)
    wanted = {name_key(n) for n in collections}
    pool = [r for r in candidates(c, start, days, today) if not r["planned"] and not r["recent"] and in_collections(r, wanted)]
    persons = household(c)
    surplus = []  # [cook entry id, recipe id, cook day, portions left], oldest first
    cooked, leftovers, empty, leftover_days = [], [], 0, 0
    day = max(start, today)
    while day < end:
        if day.isoformat() not in taken:
            surplus = [s for s in surplus if (day - s[2]).days <= LEFTOVER_DAYS and s[3] > 0]
            if persons and sum(s[3] for s in surplus) >= persons:
                need = persons
                for s in surplus:
                    n = min(need, s[3])
                    if n:
                        leftovers.append(insert_plan(c, day, s[1], n, leftover_of=s[0], meal=meal))
                        s[3] -= n
                        need -= n
                leftover_days += 1
            else:
                pick = next((r for r in pool if main_key(r["ingredients"]) not in keys and in_season(r, day)), None)
                if pick is None:
                    empty += 1
                else:
                    pool.remove(pick)
                    keys.add(main_key(pick["ingredients"]))
                    keys.discard(None)
                    n = servings or default_servings(pick["servings"])
                    pid = insert_plan(c, day, pick["id"], n, meal=meal)
                    cooked.append(pid)
                    if persons and n > persons:
                        surplus.append([pid, pick["id"], day, n - persons])
        day += timedelta(days=1)
    return cooked + leftovers, len(cooked), empty, leftover_days


def swap(c, pid, skip=(), today=None):
    """Replace the recipe of a plan entry (and of its leftover days) with the best suggestion that is not
    in its week, not in skip, in season on the entry's day and doesn't repeat a main ingredient of the week,
    from the collections the last fill used (decisions 0073, 0078). Servings and the day stay; on the shopping list the entry's recipe
    follows. None if no suggestion fits."""
    rows = run(c, "SELECT day, recipe_id FROM plan WHERE id=?", pid)
    day = date.fromisoformat(rows[0]["day"])
    start = day - timedelta(days=day.weekday())
    keys = week_keys(c, start, start + timedelta(days=7), without=pid)
    skip = set(skip) | {rows[0]["recipe_id"]}
    wanted = {name_key(n) for n in fill_options(c)["collections"]}
    pick = next((r for r in candidates(c, start, 7, today)
                 if not r["planned"] and not r["recent"] and in_season(r, day) and r["id"] not in skip
                 and main_key(r["ingredients"]) not in keys and in_collections(r, wanted)), None)
    if pick is None:
        return None
    run(c, "UPDATE plan SET recipe_id=?, thaw=NULL WHERE id=? OR leftover_of=?", pick["id"], pid, pid)
    if run(c, "SELECT id FROM shopping_recipes WHERE plan_id=?", pid):
        run(c, "UPDATE shopping_recipes SET recipe_id=?, excluded=? WHERE plan_id=?",
            pick["id"], excluded_json(c, pick["id"], None), pid)
        rebuild_list(c)
    return public(pick)
