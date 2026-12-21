"""The household size (decision 0074): how many people eat, the default servings wherever a recipe is
planned, put on the list or shown without a count of its own. None: each recipe's own servings."""
from app.db import run

KEY = "household"


def household(c):
    rows = run(c, "SELECT value FROM settings WHERE key=?", KEY)
    return int(rows[0]["value"]) if rows else None


def set_household(c, persons):
    if persons is None:
        run(c, "DELETE FROM settings WHERE key=?", KEY)
    else:
        run(c, "INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", KEY, str(persons))


def default_servings(c, recipe_servings):
    """The servings when none were given: the household's, else the recipe's, else 1."""
    return household(c) or recipe_servings or 1
