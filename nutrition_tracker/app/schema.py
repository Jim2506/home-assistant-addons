"""Database schema and versioned migrations (decisions 0025, 0045); init_db runs them at startup."""
import logging
import os
from datetime import datetime

from app import catalog, claude, claude_calls, config, db, persons
from app.db import autoincrement, ensure_column, run, tx

SCHEMA = (
    # HA users who opened the tracker; id = HA user id (ingress header), name = display name.
    "CREATE TABLE IF NOT EXISTS persons(id TEXT PRIMARY KEY, name TEXT NOT NULL, first_seen TEXT, last_seen TEXT)",
    # Per person: body data, day goals (the week goal is 7x) and where the meal slots start.
    "CREATE TABLE IF NOT EXISTS profiles(person_id TEXT PRIMARY KEY, height_cm REAL, start_weight REAL, target_weight REAL, "
    "kcal REAL, protein REAL, carbs REAL, fat REAL, noon_from TEXT, evening_from TEXT)",
    # Shared products: values per 100 g, image = thumbs/p<id>.jpg, portions = JSON [{name, grams}].
    # source: openfoodfacts, photo, manual, estimate (generic food, values estimated by the model), generic (one
    # of the general foods shipped with the add-on, decision 0079).
    "CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, ean TEXT UNIQUE, name TEXT NOT NULL, brand TEXT, "
    "quantity TEXT, package_grams REAL, piece_grams REAL, image TEXT, kcal REAL, protein REAL, carbs REAL, fat REAL, "
    "saturated_fat REAL, sugar REAL, fiber REAL, salt REAL, portions TEXT, source TEXT, created TEXT)",
    # Diary (decision 0038). id is made by the client (UUID), so sending an entry twice changes nothing.
    # Values are copied: basis = JSON snapshot of the product (per 100 g, portions), kcal..salt = totals of
    # this entry. A quick entry has no product and no basis. deleted=1 keeps the row for undo and sync.
    "CREATE TABLE IF NOT EXISTS entries(id TEXT PRIMARY KEY, person_id TEXT NOT NULL, day TEXT NOT NULL, time TEXT NOT NULL, "
    "slot TEXT NOT NULL, product_id INTEGER, name TEXT NOT NULL, brand TEXT, image TEXT, amount REAL, unit TEXT, portion TEXT, "
    "grams REAL, basis TEXT, kcal REAL, protein REAL, carbs REAL, fat REAL, saturated_fat REAL, sugar REAL, fiber REAL, "
    "salt REAL, deleted INTEGER NOT NULL DEFAULT 0, updated TEXT)",
    "CREATE INDEX IF NOT EXISTS entries_person_day ON entries(person_id, day)",
    "CREATE TABLE IF NOT EXISTS favorites(person_id TEXT NOT NULL, product_id INTEGER NOT NULL, PRIMARY KEY(person_id, product_id))",
    # Products chosen from a search, for "Zuletzt gesucht".
    "CREATE TABLE IF NOT EXISTS searched(person_id TEXT NOT NULL, product_id INTEGER NOT NULL, at TEXT NOT NULL, "
    "PRIMARY KEY(person_id, product_id))",
    # Own recipes (decision 0039), added in 0.2.0: owned by a person, private unless shared with everyone
    # (shared_all) or with chosen persons (recipe_shares). servings: portions the recipe makes; total_grams:
    # its weight when done (NULL = the sum of the items).
    "CREATE TABLE IF NOT EXISTS recipes(id INTEGER PRIMARY KEY, owner_id TEXT NOT NULL, name TEXT NOT NULL, "
    "servings REAL NOT NULL, total_grams REAL, shared_all INTEGER NOT NULL DEFAULT 0, created TEXT, updated TEXT)",
    # Items are product amounts; name/brand/image/basis are the product's, refreshed when it changes and
    # kept when it is deleted (product_id NULL then).
    "CREATE TABLE IF NOT EXISTS recipe_items(recipe_id INTEGER NOT NULL, pos INTEGER NOT NULL, product_id INTEGER, "
    "name TEXT NOT NULL, brand TEXT, image TEXT, amount REAL NOT NULL, unit TEXT NOT NULL, portion TEXT, grams REAL NOT NULL, "
    "basis TEXT NOT NULL, PRIMARY KEY(recipe_id, pos))",
    "CREATE TABLE IF NOT EXISTS recipe_shares(recipe_id INTEGER NOT NULL, person_id TEXT NOT NULL, PRIMARY KEY(recipe_id, person_id))",
    "CREATE TABLE IF NOT EXISTS recipe_favorites(person_id TEXT NOT NULL, recipe_id INTEGER NOT NULL, PRIMARY KEY(person_id, recipe_id))",
    # Body measurements (decision 0040), added in 0.3.0: one value per person, kind and day. kind: weight
    # (kg), hip, waist (cm). Private like the diary.
    "CREATE TABLE IF NOT EXISTS measurements(person_id TEXT NOT NULL, kind TEXT NOT NULL, day TEXT NOT NULL, value REAL NOT NULL, "
    "updated TEXT, PRIMARY KEY(person_id, kind, day))",
    # Persons who show their day as HA sensors (decision 0043), added in 0.6.0; key: the part of the entity
    # ids (sensor.ernaehrung_<key>_kcal_heute), fixed when switched on.
    "CREATE TABLE IF NOT EXISTS ha_sensors(person_id TEXT PRIMARY KEY, key TEXT NOT NULL UNIQUE)",
    # Claude actions per person and day (decision 0050), added in 0.6.7; only today's rows are kept.
    claude.USAGE_TABLE,
    claude_calls.TABLE,  # every answered Claude call (decision 0051)
    # The general foods (decision 0079) as last shipped, per food key (foods.json): the product it became (NULL
    # if the household had one of that name, or deleted it) and record = JSON of its name, piece weight, values
    # and portions then. catalog.sync_foods() adds a food not shipped before and updates one whose product is
    # still as shipped (decision 0081); a deleted or edited one stays as the household left it.
    "CREATE TABLE IF NOT EXISTS foods_shipped(key TEXT PRIMARY KEY, product_id INTEGER REFERENCES products(id) ON DELETE SET NULL, "
    "record TEXT NOT NULL)",
)


# Versioned via PRAGMA user_version as in the Essensplaner (decision 0025). Append only; SCHEMA keeps
# the tables as they were created (new tables may be added there).
MIGRATIONS = (
    # An entry of an own recipe (decision 0039); NULL for products, quick entries and deleted recipes.
    ("entries.recipe_id", lambda c: ensure_column(c, "entries", "recipe_id", "recipe_id INTEGER")),
    # With the Essensplaner (decision 0042): an entry of one of its recipes, and the plan entry it was
    # recorded for with "Gegessen?" (NULL otherwise).
    ("entries.planner_recipe_id, entries.plan_id", lambda c: (
        ensure_column(c, "entries", "planner_recipe_id", "planner_recipe_id INTEGER"),
        ensure_column(c, "entries", "plan_id", "plan_id INTEGER"))),
    # One diary entry per plan entry and person (decision 0045); later doubles from a double tap are removed.
    ("entries: one per plan entry", lambda c: one_entry_per_plan(c)),
    # Ids of deleted products and recipes are never given again (decision 0045).
    ("products, recipes: AUTOINCREMENT", lambda c: (autoincrement(c, "products"), autoincrement(c, "recipes"))),
    # A picture of an own recipe (decision 0075): thumbs/r<id>.jpg?v=..., NULL without.
    ("recipes.image", lambda c: ensure_column(c, "recipes", "image", "image TEXT")),
    # The BLS code of a general food or a food picked in the BLS search (decisions 0079, 0080); the foods
    # themselves are added and kept up to date at every start by catalog.sync_foods (decision 0081). This step
    # seeded them in 0.12.0, which was never released.
    ("products.bls_code", lambda c: ensure_column(c, "products", "bls_code", "bls_code TEXT")),
    # A goal of 0 is no goal (BUG-022): macro goals of 0 were stored and showed as 0 in the sensors.
    ("profiles: goal 0 is no goal", lambda c: [c.execute(f"UPDATE profiles SET {k}=NULL WHERE {k}=0")
                                               for k in ("kcal", "protein", "carbs", "fat")]),
    # The last change of a measurement (the phone's change id) and the day's value before it (BUG-045): a
    # change sent again (its answer was lost) answers the same earlier value.
    ("measurements.change, measurements.was", lambda c: (
        ensure_column(c, "measurements", "change", "change TEXT"),
        ensure_column(c, "measurements", "was", "was REAL"))),
)


def one_entry_per_plan(c):
    now = datetime.now().isoformat(timespec="seconds")
    doubles = c.execute("SELECT person_id, plan_id, min(rowid) AS keep FROM entries WHERE deleted=0 AND plan_id IS NOT NULL "
                        "GROUP BY person_id, plan_id HAVING count(*) > 1").fetchall()
    for d in doubles:
        c.execute("UPDATE entries SET deleted=1, updated=? WHERE person_id=? AND plan_id=? AND deleted=0 AND rowid<>?",
                  (now, *d))  # person_id, plan_id, keep
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS entries_plan ON entries(person_id, plan_id) WHERE deleted=0 AND plan_id IS NOT NULL")


# References between tables (table, column, parent table whose id it holds), kept by the delete
# functions by hand (decision 0063). tests/test_references.py checks that every *_id column is listed here
# or in OUTSIDE_REFERENCES, and that deleting through the API leaves nothing pointing nowhere.
REFERENCES = (
    ("profiles", "person_id", "persons"),
    ("entries", "person_id", "persons"),
    ("entries", "product_id", "products"),
    ("entries", "recipe_id", "recipes"),
    ("favorites", "person_id", "persons"),
    ("favorites", "product_id", "products"),
    ("searched", "person_id", "persons"),
    ("searched", "product_id", "products"),
    ("foods_shipped", "product_id", "products"),
    ("recipes", "owner_id", "persons"),
    ("recipe_items", "recipe_id", "recipes"),
    ("recipe_items", "product_id", "products"),
    ("recipe_shares", "recipe_id", "recipes"),
    ("recipe_shares", "person_id", "persons"),
    ("recipe_favorites", "person_id", "persons"),
    ("recipe_favorites", "recipe_id", "recipes"),
    ("measurements", "person_id", "persons"),
    ("ha_sensors", "person_id", "persons"),
)
OUTSIDE_REFERENCES = {
    ("entries", "planner_recipe_id"),  # a recipe in the Essensplaner's database
    ("entries", "plan_id"),  # a plan entry there
}


def init_db():
    persons.seen.clear()
    log = logging.getLogger("nutrition_tracker.db")
    db.create(SCHEMA, MIGRATIONS, "entries", log)
    with tx(immediate=True) as c:
        added, updated = catalog.sync_foods(c)
        if added or updated:
            log.info("general foods: %d added, %d updated", added, updated)
    with tx() as c:
        for found in db.orphans(c, REFERENCES):
            log.warning("references without their row: %s", found)
        for p in run(c, "SELECT id, image FROM products WHERE image LIKE 'thumbs/%'"):
            if not os.path.isfile(os.path.join(config.THUMBS, p["image"].split("?")[0].removeprefix("thumbs/"))):
                run(c, "UPDATE products SET image=NULL WHERE id=?", p["id"])
