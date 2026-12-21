"""Supermarket categories of ingredient and item names (decision 0076). A name already in the recipes
takes its main category there; names never seen go to the model together, in one call with the cheaper
model. Without a key, over the person's limit or when the call fails they become "Sonstiges": a missing
category must never stop a recipe from being saved."""
import logging

from app import claude, importer
from app.names import name_key
from app.recipes import ingredient_list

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


def known():
    """{name key: category} of the names in the recipes."""
    return {name_key(i["name"]): i["category"] for i in ingredient_list()}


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
    """{name: category} for every name: known ones from the recipes, the others asked in one call."""
    have = known()
    new = {}  # name key -> the first spelling, so each name is asked once
    for n in names:
        if name_key(n) not in have:
            new.setdefault(name_key(n), n)
    have |= guess(list(new.values()), person)
    return {n: have.get(name_key(n), "Sonstiges") for n in names}


def fill(ingredients, person):
    """Sets the category of the ingredients (IngredientIn) that have none ("automatic" in the editor)."""
    if open_ := [i for i in ingredients if not i.category]:
        found = categorize([i.name for i in open_], person)
        for i in open_:
            i.category = found[i.name]
