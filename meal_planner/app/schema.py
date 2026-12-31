"""Database schema, migrations (decision 0025) and the startup cleanup."""
import json
import logging
import os

from app import claude, claude_calls, config, db
from app.db import autoincrement, ensure_column, run, tx

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS recipes(id INTEGER PRIMARY KEY, title TEXT, servings INTEGER, collection TEXT, source_url TEXT, thumbnail TEXT, ingredients TEXT, steps TEXT)",
    "CREATE TABLE IF NOT EXISTS plan(id INTEGER PRIMARY KEY, day TEXT, recipe_id INTEGER, servings INTEGER)",
    # Recipes on the shopping list. plan_id is NULL for recipes added without a plan entry.
    "CREATE TABLE IF NOT EXISTS shopping_recipes(id INTEGER PRIMARY KEY, plan_id INTEGER UNIQUE, recipe_id INTEGER NOT NULL, servings INTEGER NOT NULL)",
    # manual=1: added by hand. manual=0: derived from shopping_recipes by rebuild_list().
    # cleared=1: derived item removed via "clear checked"; hidden, but kept so a rebuild doesn't resurrect it.
    # Registry of collection names (decision 0011); recipes.collection holds the name.
    "CREATE TABLE IF NOT EXISTS collections(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE)",
    "CREATE TABLE IF NOT EXISTS shopping(id INTEGER PRIMARY KEY, name TEXT, amount REAL, unit TEXT, category TEXT, checked INTEGER DEFAULT 0, manual INTEGER DEFAULT 0, cleared INTEGER DEFAULT 0)",
    # HA to-do sync: state per item name (lowercased) as of the last sync (decision 0022).
    "CREATE TABLE IF NOT EXISTS todo_sync(name TEXT PRIMARY KEY, checked INTEGER NOT NULL)",
    # Pantry staples ("Habe ich immer da"), key = casefolded name (decision 0027).
    "CREATE TABLE IF NOT EXISTS pantry(key TEXT PRIMARY KEY, name TEXT NOT NULL)",
    # Imports in the background (decisions 0026, 0030); kept across restarts.
    "CREATE TABLE IF NOT EXISTS import_jobs(id INTEGER PRIMARY KEY, url TEXT, source TEXT NOT NULL DEFAULT 'app', "
    "status TEXT NOT NULL, recipe_id INTEGER, title TEXT, error TEXT, warnings TEXT)",
    # Items added by hand, counted, for the "Häufig" suggestions on the shopping list; key = casefolded name.
    "CREATE TABLE IF NOT EXISTS manual_history(key TEXT PRIMARY KEY, name TEXT NOT NULL, count INTEGER NOT NULL)",
    # Products (decision 0034): values per 100 g, image = thumbs/p<id>.jpg, portions = JSON [{name, grams}].
    "CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, ean TEXT UNIQUE, name TEXT NOT NULL, brand TEXT, "
    "quantity TEXT, package_grams REAL, piece_grams REAL, image TEXT, kcal REAL, protein REAL, carbs REAL, fat REAL, "
    "saturated_fat REAL, sugar REAL, fiber REAL, salt REAL, portions TEXT, source TEXT, created TEXT)",
    # The product the household uses for an ingredient name; key = casefolded name.
    "CREATE TABLE IF NOT EXISTS ingredient_products(key TEXT PRIMARY KEY, name TEXT NOT NULL, product_id INTEGER NOT NULL)",
    # Generic values per 100 g for ingredient names without a product; unit_grams = JSON {unit: grams or null}.
    "CREATE TABLE IF NOT EXISTS ingredient_estimates(key TEXT PRIMARY KEY, name TEXT NOT NULL, kcal REAL, protein REAL, "
    "carbs REAL, fat REAL, unit_grams TEXT)",
    # With the Ernährungstagebuch (decision 0042): the products live there; these links point to its product
    # ids (ingredient_products keeps the links to the own products as they were before the move).
    "CREATE TABLE IF NOT EXISTS tracker_products(key TEXT PRIMARY KEY, name TEXT NOT NULL, product_id INTEGER NOT NULL)",
    # Ingredient names that need no product (decision 0079): loose goods, salt; they count with general values
    # and leave "Zutaten ohne Produkt". Added in 0.40.0; key = name_key(name).
    "CREATE TABLE IF NOT EXISTS loose_ingredients(key TEXT PRIMARY KEY, name TEXT NOT NULL)",
    # Small state of the add-on, e.g. products_moved: the day the own products went to the Ernährungstagebuch.
    "CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)",
    # Claude actions per person and day (decision 0050), added in 0.26.7; only today's rows are kept.
    claude.USAGE_TABLE,
    claude_calls.TABLE,  # every answered Claude call (decision 0051)
)


# Preparation hints that imports before 0.20.0 put into the variant note (migration 10). Only
# clear cases: "gemahlen" or "getrocknet" are kinds of product, not preparation.
PREP_PHRASES = (
    "gewürfelt", "gehackt", "geschnitten", "gerieben", "geschält", "gepresst", "zerdrückt", "zerlassen",
    "geschmolzen", "halbiert", "geviertelt", "entkernt", "abgetropft", "zimmerwarm", "lauwarm", "nach belieben",
    "nach geschmack", "zum garnieren", "zum bestreuen", "zum braten", "zum anbraten", "zum servieren",
    "in scheiben", "in streifen", "in würfeln", "in ringen", "in stücken",
)


def split_prep(note):
    """(note, prep) from an old combined note: comma-separated parts that are preparation hints move to prep."""
    parts = [p.strip() for p in (note or "").split(",") if p.strip()]
    prep = [p for p in parts if any(w in p.casefold() for w in PREP_PHRASES)]
    keep = [p for p in parts if p not in prep]
    return ", ".join(keep) or None, ", ".join(prep) or None


def move_prep_hints(c):
    for r in run(c, "SELECT id, ingredients FROM recipes"):
        ings, changed = json.loads(r["ingredients"]), False
        for i in ings:
            if i.get("prep") or not i.get("note"):
                continue
            note, prep = split_prep(i["note"])
            if prep:
                i["note"], i["prep"], changed = note, prep, True
        if changed:
            run(c, "UPDATE recipes SET ingredients=? WHERE id=?", json.dumps(ings, ensure_ascii=False), r["id"])
    for s in run(c, "SELECT id, note FROM shopping WHERE note IS NOT NULL AND manual=0"):  # the list's copy
        note, prep = split_prep(s["note"])
        if prep:
            run(c, "UPDATE shopping SET note=? WHERE id=?", note, s["id"])

# --- Migrations (decision 0025) ------------------------------------------------------------
# The schema version is SQLite's PRAGMA user_version: the number of migrations applied. At start,
# the missing ones run in order, each in one transaction with the version bump. Append new
# migrations at the end; never change, remove or reorder released ones. SCHEMA above stays as
# the tables were before migration 1, so new and old databases take the same path.
# Migrations 1-4 were ensure_column() calls before versioning existed; old databases may already
# have some of these columns, so they are idempotent.
MIGRATIONS = (
    ("shopping.cleared", lambda c: ensure_column(c, "shopping", "cleared", "cleared INTEGER DEFAULT 0")),
    ("recipes.rating", lambda c: ensure_column(c, "recipes", "rating", "rating INTEGER")),  # 1-5 stars, NULL = not rated
    # The recipes' ingredient notes, e.g. "light", shown on the shopping list.
    ("shopping.note", lambda c: ensure_column(c, "shopping", "note", "note TEXT")),
    # 1: the import found no servings and assumed 2; cleared when the recipe is saved in the editor.
    ("recipes.servings_guessed", lambda c: ensure_column(c, "recipes", "servings_guessed", "servings_guessed INTEGER DEFAULT 0")),
    # Meal prep (decision 0028): a plan entry that eats the leftovers of the plan entry it points to.
    ("plan.leftover_of", lambda c: ensure_column(c, "plan", "leftover_of", "leftover_of INTEGER")),
    # Ingredients left off the list for this recipe (decision 0027): JSON list of casefolded names.
    ("shopping_recipes.excluded", lambda c: ensure_column(c, "shopping_recipes", "excluded", "excluded TEXT")),
    # Tags besides the one collection: JSON list of names.
    ("recipes.tags", lambda c: ensure_column(c, "recipes", "tags", "tags TEXT")),
    # Frühstück / Mittag / Abend, NULL = no slot (decision 0030).
    ("plan.meal", lambda c: ensure_column(c, "plan", "meal", "meal TEXT")),
    # The household's own notes on a recipe ("next time less salt").
    ("recipes.notes", lambda c: ensure_column(c, "recipes", "notes", "notes TEXT")),
    ("ingredients: preparation hints out of the note", move_prep_hints),
    # Derived item that also has a recipe asking for "n.B." in the same unit ("1 Bund + n.B.").
    # Filled by the next rebuild of the list (decision 0032).
    ("shopping.to_taste", lambda c: ensure_column(c, "shopping", "to_taste", "to_taste INTEGER DEFAULT 0")),
    # Working/cooking time and nutrition per serving as JSON, NULL = not determined yet (decision 0033).
    ("recipes.facts", lambda c: ensure_column(c, "recipes", "facts", "facts TEXT")),
    # Own text of a plan entry without recipe ("Essen bei Oma"); recipe_id is NULL then (decision 0035).
    ("plan.title", lambda c: ensure_column(c, "plan", "title", "title TEXT")),
    # Ingredients of this plan entry that are in the freezer at home: JSON list of names (decision 0036).
    ("plan.thaw", lambda c: ensure_column(c, "plan", "thaw", "thaw TEXT")),
    # Ids of deleted plan entries and recipes are never given again: the Ernährungstagebuch keeps them
    # in its entries ("Gegessen?"), the shopping list and import jobs too (decision 0045).
    ("plan, recipes: AUTOINCREMENT", lambda c: (autoincrement(c, "plan"), autoincrement(c, "recipes"))),
    # The week view reads the plan by day; "last cooked" and the suggestions by recipe and day (decision 0063).
    ("plan indexes", lambda c: (c.execute("CREATE INDEX IF NOT EXISTS plan_day ON plan(day)"),
                                c.execute("CREATE INDEX IF NOT EXISTS plan_recipe_day ON plan(recipe_id, day)"))),
    # 1: the ingredients follow today's rules (imported since 0.32.0, or tidied); 0: older (decision 0068).
    ("recipes.tidied", lambda c: ensure_column(c, "recipes", "tidied", "tidied INTEGER DEFAULT 0")),
    # Pairs of recipes the household said are no duplicates (decision 0068); a < b.
    ("not_duplicates", lambda c: c.execute(
        "CREATE TABLE IF NOT EXISTS not_duplicates(a INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE, "
        "b INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE, PRIMARY KEY(a, b))")),
    # The other collections a recipe is in besides recipes.collection: JSON list of names, NULL = none (decision 0071).
    ("recipes.also_in", lambda c: ensure_column(c, "recipes", "also_in", "also_in TEXT")),
    # An item added by hand whose category isn't known yet: since when it waits for the model (UTC ISO time,
    # NULL = sorted in); and the category a name added by hand has, learned from the model or chosen (decision 0077).
    ("shopping.category_pending, manual_history.category", lambda c: (
        ensure_column(c, "shopping", "category_pending", "category_pending TEXT"),
        ensure_column(c, "manual_history", "category", "category TEXT"))),
    # The seasons a recipe fits as a JSON list ("Herbst", "Winter"; all four: the whole year), NULL = not determined
    # yet; suggestions leave out what is out of season (decision 0078).
    ("recipes.seasons", lambda c: ensure_column(c, "recipes", "seasons", "seasons TEXT")),
    # Deleting or tidying a recipe looks up its list entries; the week view sums each cook day's leftover days
    # (review BE-8). shopping_recipes.plan_id is UNIQUE, so it has its index already.
    ("shopping_recipes.recipe_id, plan.leftover_of indexes", lambda c: (
        c.execute("CREATE INDEX IF NOT EXISTS shopping_recipes_recipe ON shopping_recipes(recipe_id)"),
        c.execute("CREATE INDEX IF NOT EXISTS plan_leftover_of ON plan(leftover_of)"))),
    # The latest changes of the app's shopping list queue, by the id the app gave them, with their answer (JSON): one
    # sent again changes nothing (decision 0103). seq: their order, the oldest are dropped (shopping.once).
    ("applied_changes", lambda c: c.execute(
        "CREATE TABLE IF NOT EXISTS applied_changes(seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, answer TEXT NOT NULL)")),
)


# References between tables (table, column, parent table whose id it holds), kept by the delete
# functions by hand (decision 0063). tests/test_references.py checks that every *_id column is listed here
# or in OUTSIDE_REFERENCES, and that deleting through the API leaves nothing pointing nowhere.
REFERENCES = (
    ("plan", "recipe_id", "recipes"),
    ("plan", "leftover_of", "plan"),
    ("shopping_recipes", "plan_id", "plan"),
    ("shopping_recipes", "recipe_id", "recipes"),
    ("ingredient_products", "product_id", "products"),
)
OUTSIDE_REFERENCES = {
    ("import_jobs", "recipe_id"),  # history of an import; the recipe may be deleted since
    ("tracker_products", "product_id"),  # a product in the Ernährungstagebuch's database
}


def init_db():
    log = logging.getLogger("meal_planner.db")
    db.create(SCHEMA, MIGRATIONS, "recipes", log)
    with tx() as c:
        for found in db.orphans(c, REFERENCES):
            log.warning("references without their row: %s", found)
        # Jobs still running belonged to the previous start: they won't finish anymore.
        run(c, "UPDATE import_jobs SET status='failed', error=? WHERE status='running'",
            "Abgebrochen: Das Add-on wurde während des Imports neu gestartet. Bitte noch einmal importieren.")
        # Pictures whose file is gone (deleted by hand, restored backup without thumbs/) show as broken images.
        for r in run(c, "SELECT id, thumbnail FROM recipes WHERE thumbnail LIKE 'thumbs/%'"):
            if not os.path.isfile(os.path.join(config.THUMBS, r["thumbnail"].split("?")[0].removeprefix("thumbs/"))):
                run(c, "UPDATE recipes SET thumbnail=NULL WHERE id=?", r["id"])
        for p in run(c, "SELECT id, image FROM products WHERE image LIKE 'thumbs/%'"):
            if not os.path.isfile(os.path.join(config.THUMBS, p["image"].split("?")[0].removeprefix("thumbs/"))):
                run(c, "UPDATE products SET image=NULL WHERE id=?", p["id"])
        # Register the default and every collection name already used by recipes (oldest first).
        run(c, "INSERT OR IGNORE INTO collections(name) VALUES(?)", DEFAULT_COLLECTION)
        run(c, "INSERT OR IGNORE INTO collections(name) SELECT collection FROM recipes "
               "WHERE trim(coalesce(collection,''))<>'' GROUP BY collection ORDER BY min(id)")


DEFAULT_COLLECTION = "Unsortiert"


def ensure_collection(c, name):
    """Register a collection name if new; return its canonical spelling (names are case-insensitive)."""
    name = (name or "").strip() or DEFAULT_COLLECTION
    run(c, "INSERT OR IGNORE INTO collections(name) VALUES(?)", name)
    return run(c, "SELECT name FROM collections WHERE name=?", name)[0]["name"]


def also_in_json(c, names, main):
    """The stored also_in of a recipe in collection main: the other names, registered, canonical, each once,
    without main; None for none (decision 0071)."""
    out = []
    for name in names or []:
        name = ensure_collection(c, name)
        if name.casefold() != main.casefold() and name.casefold() not in {n.casefold() for n in out}:
            out.append(name)
    return json.dumps(out, ensure_ascii=False) if out else None
