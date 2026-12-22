"""The household size (decisions 0074, 0078): how many people eat at a meal. Recipes are planned, bought
and shown with their own servings; the household tells how far they go: what is left for the leftover
days of a meal prep, and where portions are missing. None: not given."""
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


def default_servings(recipe_servings):
    """The servings when none were given: the recipe's (decision 0078), else 1."""
    return recipe_servings or 1


def shares(cooked, days, persons):
    """Meal prep (decision 0078): how the cooked portions go over the days. The cook day and each day after it
    eat what the household eats while there is enough; without a household size the portions are split evenly.
    A day can get 0 (nothing left for it)."""
    if not persons:
        base, extra = divmod(cooked, days)
        return [base + (n < extra) for n in range(days)]
    out, left = [], cooked
    for _ in range(days):
        out.append(min(persons, left))
        left -= out[-1]
    return out
