"""Supermarket categories of ingredient and item names (decision 0076). A name already in the recipes
takes its main category there, a name added to the list by hand the one learned for it; names never seen
go to the model together, in one call with the cheaper model. Without a key, over the person's limit or
when the call fails they become "Sonstiges": a missing category must never stop a recipe from being saved.

Items added to the shopping list by hand (decision 0077) wait for their category: while the list is being
written (at home, often the evening before) nothing is asked; once no item came for QUIET_S, all waiting
ones go to the model in one call (sort_in_list, every CHECK_S from main.py)."""
import json
import logging
from datetime import UTC, datetime

from app import claude, importer
from app.db import q, run, tx
from app.names import name_key
from app.recipes import ingredient_list, recipe_ingredients

log = logging.getLogger("categories")

TOOL = {
    "name": "save_categories",
    "description": "Speichert die Kategorie jedes Namens. Immer genau einmal aufrufen, mit jedem Namen genau einmal.",
    "input_schema": {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}, "category": {"type": "string", "enum": importer.CATEGORIES}},
                    "required": ["name", "category"],
                },
            },
        },
        "required": ["items"],
    },
}
SYSTEM = """Du ordnest Zutaten und Einkaufsartikel den Abteilungen eines deutschen Supermarkts zu
und gibst sie mit dem Werkzeug save_categories zurück, ohne weiteren Text.
Gib jeden Namen genau einmal zurück, genau so geschrieben wie gefragt.
Regeln:
- Frisches Obst, Gemüse, Kräuter und Salat: 'Obst & Gemüse'. Tiefgekühltes: 'Tiefkühl'.
- Trockene Gewürze, Öle, Essig, Brühe und Soßen: 'Gewürze, Öle & Soßen'. Mehl, Zucker und Backzutaten: 'Konserven & Vorräte'.
- Was kein Lebensmittel ist oder in keine Abteilung passt (z. B. Spülmittel, Klopapier, Backpapier): 'Sonstiges'."""


CHECK_S = 30
QUIET_S = 120  # no new item for two minutes: the list is written
MAX_WAIT_S = 600  # and none waits longer than ten
LIST_PERSON = "list"  # items added by hand count as one person against the daily limit, like shared links


def known():
    """{name key: category} of the names in the recipes and of those added by hand with a learned category."""
    have = {name_key(i["name"]): i["category"] for i in ingredient_list()}
    have |= {r["key"]: r["category"] for r in q("SELECT key, category FROM manual_history WHERE category IS NOT NULL")}
    return have


def guess(names, person):
    """{name key: category} from the model for names; {} when it can't be asked. Counts one action of person."""
    if not names or not claude.available():
        return {}
    try:
        claude.spend(person)
        answer = claude.call_tool(SYSTEM, TOOL, [{"type": "text", "text": "\n".join(names)}],
                                  "Modell hat keine Kategorien geliefert", max_tokens=200 + 40 * len(names))
    except Exception as e:  # the limit, no connection, an odd answer: the names stay "Sonstiges"
        log.warning("No categories for %d names: %s", len(names), e)
        return {}
    items = answer.get("items") if isinstance(answer, dict) else None
    if not isinstance(items, list):
        return {}
    return {name_key(a["name"]): a["category"] for a in items
            if isinstance(a, dict) and isinstance(a.get("name"), str) and a.get("category") in importer.CATEGORIES}


def categorize(names, person):
    """({name: category} for every name, {name key: category} the model gave): known ones from the recipes,
    the others asked in one call."""
    have = known()
    new = {}  # name key -> the first spelling, so each name is asked once
    for n in names:
        if name_key(n) not in have:
            new.setdefault(name_key(n), n)
    guessed = guess(list(new.values()), person)
    have |= guessed
    return {n: have.get(name_key(n), "Sonstiges") for n in names}, guessed


def fill(ingredients, person):
    """Sets the category of the ingredients (IngredientIn) that have none ("automatic" in the editor)."""
    if open_ := [i for i in ingredients if not i.category]:
        found, _ = categorize([i.name for i in open_], person)
        for i in open_:
            i.category = found[i.name]


# --- The shopping list (decision 0077) ------------------------------------------------------------

def now_text():
    return datetime.now(UTC).isoformat(timespec="seconds")


def learn(c, name, category):
    """Remembers the category of a name for items added by hand (a count of 0 adds no "Häufig" chip)."""
    run(c, "INSERT INTO manual_history(key,name,count,category) VALUES(?,?,0,?) "
           "ON CONFLICT(key) DO UPDATE SET category=excluded.category", name_key(name), name.strip(), category)


def set_category(c, name, category):
    """The category of a name everywhere: its items on the list (no longer waiting), what is learned for it and
    its ingredients in the recipes, so the next rebuild of the list keeps it."""
    key = name_key(name)
    for r in run(c, "SELECT id, name FROM shopping"):
        if name_key(r["name"]) == key:
            run(c, "UPDATE shopping SET category=?, category_pending=NULL WHERE id=?", category, r["id"])
    learn(c, name, category)
    for rid, ings in recipe_ingredients(c):
        hit = [i for i in ings if name_key(i.get("name")) == key and i.get("category") != category]
        for i in hit:
            i["category"] = category
        if hit:
            run(c, "UPDATE recipes SET ingredients=? WHERE id=?", json.dumps(ings, ensure_ascii=False), rid)


def sort_in_list(now=None, person=LIST_PERSON):
    """Gives the waiting items their category, all in one call, once no item came for QUIET_S (or the first
    waited MAX_WAIT_S). What the model gave is learned for next time. Returns the number sorted in."""
    rows = q("SELECT id, name, category_pending FROM shopping WHERE category_pending IS NOT NULL")
    if not rows:
        return 0
    now = now or datetime.now(UTC)
    waited = [(now - datetime.fromisoformat(r["category_pending"])).total_seconds() for r in rows]
    if min(waited) < QUIET_S and max(waited) < MAX_WAIT_S:
        return 0
    found, guessed = categorize([r["name"] for r in rows], person)
    with tx() as c:
        for r in rows:  # unless deleted or chosen by hand meanwhile
            run(c, "UPDATE shopping SET category=?, category_pending=NULL WHERE id=? AND category_pending IS NOT NULL",
                found[r["name"]], r["id"])
            if name_key(r["name"]) in guessed:
                learn(c, r["name"], guessed[name_key(r["name"])])
    log.info("Sorted %d item(s) into categories, %d from the model", len(rows), len(guessed))
    return len(rows)
