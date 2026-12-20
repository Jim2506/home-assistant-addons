import asyncio
import json
import logging
import mimetypes
import os
import re
import sqlite3
import threading
import time
import base64
from collections import Counter
from contextlib import asynccontextmanager, contextmanager
from datetime import date, timedelta
from typing import Annotated, Literal
from urllib.parse import urlparse

import requests
from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints, field_validator
from starlette.concurrency import run_in_threadpool

# Add-on options must be in the environment before the importer is imported
# (it reads ANTHROPIC_MODEL at import time).
try:
    OPTS = json.load(open("/data/options.json"))
except Exception:
    OPTS = {}
if OPTS.get("anthropic_api_key"):
    os.environ["ANTHROPIC_API_KEY"] = OPTS["anthropic_api_key"]
if OPTS.get("model"):
    os.environ["ANTHROPIC_MODEL"] = OPTS["model"]
from app import ha_sensors, importer, link, products, share, similar, todo_sync, updater  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

# Frontend ES modules must be served as JavaScript; some platforms (Windows registry) map .js to text/plain.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

# MEAL_PLANNER_DATA overrides the data folder (tests, local dev); in HA it is /data.
BASE = os.environ.get("MEAL_PLANNER_DATA") or ("/data" if os.path.isdir("/data") else ".")
DB = f"{BASE}/meal_planner.db"
THUMBS = f"{BASE}/thumbs"
DEFAULT_SERVINGS = 2  # assumed when an imported recipe doesn't say
STATIC = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(THUMBS, exist_ok=True)


SESSION_COOKIES = f"{BASE}/instagram_session.txt"  # generated from the instagram_sessionid option


def instagram_login(opts):
    """Cookie file for Instagram fetches, and a German note when the configured login can't be used.

    The session ID option wins over a cookies.txt path; it is written to SESSION_COOKIES for yt-dlp.
    """
    sid = (opts.get("instagram_sessionid") or "").strip()
    if sid:
        try:
            return importer.write_session_cookies(sid, SESSION_COOKIES), None
        except ValueError as e:
            return None, str(e)
    if os.path.exists(SESSION_COOKIES):  # option was cleared: don't keep the session around
        os.remove(SESSION_COOKIES)
    path = (opts.get("instagram_cookies") or "").strip()
    if not path:
        return None, None
    if os.path.isfile(path):
        return path, None
    return None, f"Cookie-Datei {path} nicht gefunden"


@contextmanager
def tx(immediate=False):
    """One connection, one transaction: commit on success, roll back on error. immediate: take the write
    lock at the start, so what is read in it can't change before it is written (check, then insert;
    decision 0045)."""
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        with c:
            if immediate:
                c.execute("BEGIN IMMEDIATE")
            yield c
    finally:
        c.close()


def run(c, sql, *a):
    cur = c.execute(sql, a)
    return [dict(r) for r in cur.fetchall()] if cur.description else cur.lastrowid


def q(sql, *a):
    with tx() as c:
        return run(c, sql, *a)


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
    # Small state of the add-on, e.g. products_moved: the day the own products went to the Ernährungstagebuch.
    "CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)",
)


def ensure_column(c, table, column, ddl):
    """Add a column to an existing table if it is missing (idempotent, for migrations)."""
    if column not in {r["name"] for r in run(c, f"PRAGMA table_info({table})")}:
        run(c, f"ALTER TABLE {table} ADD COLUMN {ddl}")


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

def autoincrement(c, table):
    """Rebuild a table with AUTOINCREMENT ids: without, SQLite gives the id of a deleted newest row to the
    next one, and what pointed to the old row (the other add-on, a diary entry) points to the new one
    (decision 0045). Columns, constraints and indexes stay as they are."""
    sql = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()[0]
    if "AUTOINCREMENT" in sql.upper():
        return
    new = re.sub(rf'^CREATE TABLE "?{table}"?\s*\(', f"CREATE TABLE {table}_new(", sql, count=1)
    assert new != sql and "id INTEGER PRIMARY KEY," in new, sql
    c.execute(new.replace("id INTEGER PRIMARY KEY,", "id INTEGER PRIMARY KEY AUTOINCREMENT,", 1))
    c.execute(f"INSERT INTO {table}_new SELECT * FROM {table}")
    indexes = [r[0] for r in c.execute("SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (table,))]
    c.execute(f"DROP TABLE {table}")
    c.execute(f"ALTER TABLE {table}_new RENAME TO {table}")
    for s in indexes:
        c.execute(s)
    if top := c.execute(f"SELECT max(id) FROM {table}").fetchone()[0]:
        c.execute("INSERT INTO sqlite_sequence(name, seq) VALUES(?, ?)", (table, top))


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
)


def schema_version(c):
    return c.execute("PRAGMA user_version").fetchone()[0]


def migrate():
    """Apply missing migrations. Before changing a database with data, a copy is saved next to it
    (meal_planner.db.before-vN.bak, overwritten by the next migration to vN)."""
    c = sqlite3.connect(DB, timeout=15, isolation_level=None)  # transactions explicit: DDL must not autocommit
    c.row_factory = sqlite3.Row
    try:
        version = schema_version(c)
        if version > len(MIGRATIONS):
            raise RuntimeError(f"database schema v{version} is newer than this add-on (v{len(MIGRATIONS)}); "
                               "install the newer add-on version or restore a backup")
        if version == len(MIGRATIONS):
            return
        if c.execute("SELECT EXISTS(SELECT 1 FROM recipes)").fetchone()[0]:
            backup = sqlite3.connect(f"{DB}.before-v{len(MIGRATIONS)}.bak")
            c.backup(backup)
            backup.close()
        for number, (name, step) in enumerate(MIGRATIONS[version:], version + 1):
            c.execute("BEGIN IMMEDIATE")
            try:
                step(c)
                c.execute(f"PRAGMA user_version={number}")
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise
            logging.getLogger("meal_planner.db").info("migration %d applied: %s", number, name)
    finally:
        c.close()


def init_db():
    with tx() as c:
        for stmt in SCHEMA:
            run(c, stmt)
    migrate()
    with tx() as c:
        # Jobs still running belonged to the previous start: they won't finish anymore.
        run(c, "UPDATE import_jobs SET status='failed', error=? WHERE status='running'",
            "Abgebrochen: Das Add-on wurde während des Imports neu gestartet. Bitte noch einmal importieren.")
        # Pictures whose file is gone (deleted by hand, restored backup without thumbs/) show as broken images.
        for r in run(c, "SELECT id, thumbnail FROM recipes WHERE thumbnail LIKE 'thumbs/%'"):
            if not os.path.isfile(os.path.join(THUMBS, r["thumbnail"].split("?")[0].removeprefix("thumbs/"))):
                run(c, "UPDATE recipes SET thumbnail=NULL WHERE id=?", r["id"])
        for p in run(c, "SELECT id, image FROM products WHERE image LIKE 'thumbs/%'"):
            if not os.path.isfile(os.path.join(THUMBS, p["image"].split("?")[0].removeprefix("thumbs/"))):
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


init_db()


class ImportIn(BaseModel):
    url: str | None = None
    caption: str | None = None
    collection: str = "Unsortiert"
    force: bool = False  # import even if the link is already saved
    # Photos/screenshots of a recipe as base64 JPEGs (the frontend scales them down).
    images: list[Annotated[str, StringConstraints(max_length=4_000_000)]] | None = Field(None, max_length=importer.MAX_IMAGES)


Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
IngredientName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
TagName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]


def unique_names(names):
    """Without empty names and case-insensitive duplicates, first spelling kept."""
    seen, result = set(), []
    for n in names:
        if n and n.casefold() not in seen:
            seen.add(n.casefold())
            result.append(n)
    return result


class IngredientIn(BaseModel):
    """Same shape the importer produces, so manual and imported recipes are interchangeable."""
    name: RequiredText
    amount: float | None = Field(None, ge=0)
    unit: Literal[tuple(importer.UNITS)] | None = None
    note: Text | None = None  # variant that matters when buying ("light"); shown on the shopping list
    prep: Text | None = None  # preparation hint ("gewürfelt"); only shown in the recipe
    category: Literal[tuple(importer.CATEGORIES)] = "Sonstiges"

    @field_validator("note", "prep")
    @classmethod
    def empty_note_is_none(cls, v):
        return v or None


class NutritionIn(BaseModel):
    """Per serving."""
    kcal: int | None = Field(None, ge=0, le=10000)
    protein: int | None = Field(None, ge=0, le=1000)
    carbs: int | None = Field(None, ge=0, le=1000)
    fat: int | None = Field(None, ge=0, le=1000)


class FactsIn(BaseModel):
    """Times and nutrition (decision 0033); *_estimated: guessed by the model, not from the source."""
    prep_minutes: int | None = Field(None, ge=0, le=10000)
    cook_minutes: int | None = Field(None, ge=0, le=10000)
    times_estimated: bool = False
    nutrition: NutritionIn | None = None
    nutrition_estimated: bool = False


def facts_json(f):
    """FactsIn or the importer's dict -> stored JSON; None when there is no value at all."""
    if f is None:
        return None
    d = f.model_dump() if isinstance(f, BaseModel) else dict(f)
    if d.get("nutrition") and not any(v is not None for v in d["nutrition"].values()):
        d["nutrition"] = None
    if d.get("prep_minutes") is None and d.get("cook_minutes") is None and not d.get("nutrition"):
        return None
    return json.dumps(d, ensure_ascii=False)


class RecipeIn(BaseModel):
    """Manual creation and full edit of a recipe (thumbnail is kept as is)."""
    title: RequiredText
    servings: int = Field(ge=1, le=100)
    collection: Text = "Unsortiert"
    source_url: str | None = None
    ingredients: list[IngredientIn] = Field(default_factory=list, max_length=200)
    steps: list[str] = Field(default_factory=list, max_length=100)
    tags: list[TagName] | None = Field(None, max_length=20)  # None keeps the stored tags
    facts: FactsIn | None = None  # omitted: kept; null or no values: removed

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, v):
        return None if v is None else unique_names(v)

    @field_validator("collection")
    @classmethod
    def default_collection(cls, v):
        return v or "Unsortiert"

    @field_validator("steps")
    @classmethod
    def drop_empty_steps(cls, v):
        return [s.strip() for s in v if s.strip()]

    @field_validator("source_url")
    @classmethod
    def http_only(cls, v):
        v = (v or "").strip() or None
        if v and urlparse(v).scheme not in ("http", "https"):
            raise ValueError("only http(s) links")
        return v


MEALS = ("Frühstück", "Mittag", "Abend")  # optional slot of a plan entry, in day order


PlanTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class PlanIn(BaseModel):
    """One day, or several days. meal_prep: cook once on the first day for all of them; the
    other days eat the leftovers (decision 0028). servings are per day.
    Instead of recipe_id a title: an entry without recipe, only as a reminder (decision 0035)."""
    day: date | None = None
    days: list[date] | None = Field(None, max_length=14)
    recipe_id: int | None = None
    title: PlanTitle | None = None
    servings: int | None = Field(None, ge=1, le=100)
    meal_prep: bool = False
    meal: Literal[MEALS] | None = None
    leftover_of: int | None = None  # one day only: eats the leftovers of this entry (undo of a delete)


class PlanMoveIn(BaseModel):
    day: date | None = None
    title: PlanTitle | None = None  # entries without recipe only
    # Ingredients in the freezer for this entry (decision 0036); None keeps, [] clears. Recipe entries only.
    thaw: list[IngredientName] | None = Field(None, max_length=50)
    servings: int | None = Field(None, ge=1, le=100)
    meal: Literal[(*MEALS, "")] | None = None  # "" removes the slot, None keeps it


class PlanCopyIn(BaseModel):
    source: date  # first day of the week to copy
    target: date  # first day it is copied to
    days: int = Field(7, ge=1, le=31)


class ListServingsIn(BaseModel):
    servings: int | None = Field(None, ge=1, le=100)
    excluded: list[IngredientName] | None = Field(None, max_length=200)


class ListRecipeIn(BaseModel):
    """Either a plan entry, or a recipe (with optional servings) without plan entry.
    excluded: ingredient names left off the list; None = the pantry staples."""
    plan_id: int | None = None
    recipe_id: int | None = None
    servings: int | None = Field(None, ge=1)
    excluded: list[IngredientName] | None = Field(None, max_length=200)


class PantryIn(BaseModel):
    name: IngredientName
    have: bool


class RangeIn(BaseModel):
    start: date  # inclusive
    end: date  # exclusive


class ItemIn(BaseModel):
    name: str = Field(max_length=200)


class CheckIn(BaseModel):
    checked: bool


class RestoreRecipeIn(BaseModel):
    """A recipe that was on the list, as the delete answered it."""
    plan_id: int | None = None
    recipe_id: int
    servings: int = Field(ge=1, le=1000)
    excluded: list[IngredientName] = Field([], max_length=200)


class RestoreItemIn(BaseModel):
    """An item that was on the list. manual=False: derived from a recipe, only its state is restored."""
    name: RequiredText
    amount: float | None = Field(None, ge=0, le=1_000_000)
    unit: Text | None = None
    category: Text | None = None
    note: Text | None = None
    to_taste: bool = False
    checked: bool = False
    manual: bool = False
    cleared: bool = False


class RestoreIn(BaseModel):
    """Undo of a removal from the shopping list (decision 0048)."""
    recipes: list[RestoreRecipeIn] = Field([], max_length=200)
    items: list[RestoreItemIn] = Field([], max_length=2000)


class CheckByKeyIn(BaseModel):
    """Check-off addressed by (name, unit): item ids change on every rebuild_list()."""
    name: RequiredText
    unit: Text | None = None
    checked: bool


class TodoStore:
    """The shopping list as todo_sync.TodoSync sees it. Names are compared lowercased in Python:
    SQLite's lower() only knows ASCII ("Äpfel")."""

    @staticmethod
    def read():
        return q("SELECT name,amount,unit,note,to_taste,checked,manual FROM shopping WHERE cleared=0")

    @staticmethod
    def check(lname, checked):
        with tx() as c:
            for r in run(c, "SELECT id,name FROM shopping WHERE cleared=0"):
                if r["name"].strip().lower() == lname:
                    run(c, "UPDATE shopping SET checked=? WHERE id=?", int(checked), r["id"])

    @staticmethod
    def add(name):
        """Manual item from HA; skipped if the name is already on the list (a retried sync)."""
        with tx() as c:
            if any(r["name"].strip().lower() == name.strip().lower() for r in run(c, "SELECT name FROM shopping WHERE cleared=0")):
                return
            run(c, "INSERT INTO shopping(name,category,manual) VALUES(?,?,1)", name.strip(), "Sonstiges")
            remember_manual(c, name.strip())

    @staticmethod
    def last():
        return {r["name"]: bool(r["checked"]) for r in q("SELECT name,checked FROM todo_sync")}

    @staticmethod
    def save_last(mapping):
        with tx() as c:
            run(c, "DELETE FROM todo_sync")
            for name, checked in mapping.items():
                run(c, "INSERT INTO todo_sync(name,checked) VALUES(?,?)", name, int(checked))


todo = None  # todo_sync.TodoSync while syncing with an HA to-do list
sensors = None  # ha_sensors.PlanSensors while publishing the plan to HA


def log_instagram_login():
    """One line at startup, so the add-on log shows whether imports use a login."""
    cookies, note = instagram_login(OPTS)
    log = logging.getLogger("meal_planner.instagram")
    if note:
        log.warning("Instagram login not usable: %s", note)
    elif cookies:
        log.info("Instagram login: %s", "session ID" if cookies == SESSION_COOKIES else f"cookie file {cookies}")
    else:
        log.info("Instagram login: none (imports work without one until Instagram asks for a login)")


THAW_CATEGORIES = {"frozen": "Tiefkühl", "meat_fish": "Fleisch & Fisch"}


def plan_of_day(day):
    """The meals of one day for the HA sensors; frozen / meat_fish: what may need thawing (not for leftovers)."""
    meals = []
    for r in get_plan(day, 1):
        leftover = bool(r["leftover_of"])
        ings = [] if leftover or not r["recipe_id"] else recipe(r["recipe_id"])["ingredients"]
        meals.append({"title": r["title"], "meal": r["meal"], "servings": r["servings"], "leftover": leftover,
                      **{key: [i["name"] for i in ings if i.get("category") == cat] for key, cat in THAW_CATEGORIES.items()},
                      "thaw": [] if leftover else r["thaw"]})
    return meals


@asynccontextmanager
async def lifespan(_app):
    """Inside HA (Supervisor token present): import links shared to HA from the Companion app,
    keep yt-dlp current (unless switched off) and sync with an HA to-do list (if configured)."""
    global todo, sensors
    tasks = []
    log_instagram_login()
    if token := os.environ.get("SUPERVISOR_TOKEN"):
        from websockets.asyncio.client import connect
        tasks.append(asyncio.create_task(share.ShareListener(token, import_jobs.run_shared, connect).run()))
        if OPTS.get("plan_sensors", True):
            sensors = ha_sensors.PlanSensors(token, plan_of_day)
            tasks.append(asyncio.create_task(sensors.run()))
        if OPTS.get("update_ytdlp", True):
            tasks.append(asyncio.create_task(updater.keep_ytdlp_current()))
        if entity := (OPTS.get("todo_entity") or "").strip():
            todo = todo_sync.TodoSync(todo_sync.HaTodo(token, entity), TodoStore)
            tasks.append(asyncio.create_task(todo.run()))
    yield
    todo = sensors = None
    for t in tasks:
        t.cancel()


app = FastAPI(lifespan=lifespan)

# The Ernährungstagebuch, if installed in the same Home Assistant (decision 0042).
TRACKER = link.Partner("meal_planner", "nutrition_tracker", 8100, "NUTRITION_TRACKER_URL")


@app.middleware("http")
async def only_ingress(request: Request, call_next):
    """Inside HA only through ingress; api/link/... is for the Ernährungstagebuch's calls over the
    internal network, not for the browser (decisions 0042, 0044)."""
    path, caller = request.url.path, request.client.host if request.client else ""
    if not await run_in_threadpool(TRACKER.admits, path, caller):
        detail = "Nur das Ernährungstagebuch darf das." if path.startswith("/api/link/") else "Nur über Home Assistant erreichbar."
        return JSONResponse(status_code=403, content={"detail": detail})
    return await call_next(request)


@app.middleware("http")
async def revalidate_static(request: Request, call_next):
    """Frontend files and thumbnails: always revalidate (cheap 304s), so phones never mix
    cached modules of an old add-on version with new ones."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    elif request.method != "GET" and response.status_code < 400:
        if todo:
            todo.changed()  # any change may touch the shopping list: sync it to HA now, not in 15 s
        if sensors and request.url.path.startswith(("/api/plan", "/api/recipes")):
            sensors.changed()
    return response

# German labels for validation errors; FastAPI's default messages are English.
FIELD_LABELS = {
    "title": "Titel", "servings": "Portionen", "collection": "Sammlung", "source_url": "Quelle",
    "ingredients": "Zutaten", "steps": "Zubereitung", "name": "Name", "amount": "Menge", "unit": "Einheit",
    "note": "Hinweis", "category": "Kategorie", "day": "Datum", "recipe_id": "Rezept", "plan_id": "Planeintrag",
    "start": "Start", "end": "Ende", "days": "Tage", "checked": "Abgehakt", "url": "Link", "caption": "Text",
    "names": "Zutaten", "target": "Neuer Name", "rating": "Bewertung", "prep": "Zubereitungshinweis",
    "tags": "Schlagwörter", "force": "Trotzdem importieren", "meal_prep": "Meal Prep",
    "source": "Quellwoche", "leftover_of": "Kochtag", "images": "Bilder", "meal": "Mahlzeit", "notes": "Notizen", "facts": "Zeiten und Nährwerte", "prep_minutes": "Arbeitszeit",
    "cook_minutes": "Koch-/Backzeit", "kcal": "kcal", "protein": "Eiweiß", "carbs": "Kohlenhydrate", "fat": "Fett", "excluded": "Weggelassene Zutaten", "have": "Vorrat", "recipes": "Rezepte",
    "format": "Format", "ean": "EAN", "brand": "Marke", "quantity": "Füllmenge", "package_grams": "Packungsgewicht",
    "piece_grams": "Gewicht pro Stück", "saturated_fat": "Gesättigte Fettsäuren", "sugar": "Zucker",
    "fiber": "Ballaststoffe", "salt": "Salz", "portions": "Portionen", "grams": "Gramm", "image_url": "Bild",
    "photo": "Foto", "product_id": "Produkt", "thaw": "Im Tiefkühler", "image": "Foto", "products": "Produkte", "links": "Zutaten",
    "eid": "Eintrag", "items": "Artikel", "to_taste": "Nach Belieben", "manual": "Von Hand", "cleared": "Entfernt",
}


@app.exception_handler(RequestValidationError)
async def german_validation_error(request: Request, exc: RequestValidationError):
    def where(loc):
        parts = [p for p in loc if p not in ("body", "query", "path")]
        return " ".join(f"{p + 1}." if isinstance(p, int) else FIELD_LABELS.get(p, str(p)) for p in parts) or "Anfrage"

    fields = dict.fromkeys(where(e["loc"]) for e in exc.errors())
    return JSONResponse(status_code=422, content={"detail": "Ungültige Eingabe: " + ", ".join(fields)})


@app.get("/api/health")
def health():
    """For the Supervisor's watchdog (config.yaml, decision 0046): the app answers and the database opens."""
    q("SELECT 1")
    return {"ok": True}


@app.get("/api/meta")
def meta():
    """Allowed units and categories (store order) for the recipe editor."""
    return {"units": importer.UNITS, "categories": importer.CATEGORIES}


# --- Recipes -----------------------------------------------------------------

def parse_recipe(r):
    r["ingredients"] = json.loads(r["ingredients"])
    r["steps"] = json.loads(r["steps"])
    r["tags"] = json.loads(r.get("tags") or "[]")
    r["facts"] = json.loads(r.get("facts") or "null")
    return r


@app.get("/api/recipes")
def recipes():
    """Newest first. last_cooked: the latest planned day up to today (None: never planned so far)."""
    return [parse_recipe(r) for r in q(
        "SELECT r.*, (SELECT MAX(p.day) FROM plan p WHERE p.recipe_id=r.id AND p.day<=?) last_cooked "
        "FROM recipes r ORDER BY r.id DESC", date.today().isoformat())]


def recipe_values(b: RecipeIn, collection):
    return (b.title, b.servings, collection, b.source_url,
            json.dumps([i.model_dump() for i in b.ingredients], ensure_ascii=False),
            json.dumps(b.steps, ensure_ascii=False))


@app.post("/api/recipes")
def create_recipe(b: RecipeIn):
    with tx() as c:
        rid = run(c, "INSERT INTO recipes(title,servings,collection,source_url,ingredients,steps,tags,facts) VALUES(?,?,?,?,?,?,?,?)",
                  *recipe_values(b, ensure_collection(c, b.collection)), json.dumps(b.tags or [], ensure_ascii=False),
                  facts_json(b.facts))
    return recipe(rid)


@app.put("/api/recipes/{rid}")
def update_recipe(rid: int, b: RecipeIn):
    with tx() as c:
        cur = c.execute("UPDATE recipes SET title=?,servings=?,collection=?,source_url=?,ingredients=?,steps=?,servings_guessed=0 WHERE id=?",
                        (*recipe_values(b, ensure_collection(c, b.collection)), rid))
        if not cur.rowcount:
            raise HTTPException(404, "Rezept nicht gefunden")
        if b.tags is not None:
            run(c, "UPDATE recipes SET tags=? WHERE id=?", json.dumps(b.tags, ensure_ascii=False), rid)
        if "facts" in b.model_fields_set:
            run(c, "UPDATE recipes SET facts=? WHERE id=?", facts_json(b.facts), rid)
        rebuild_list(c)  # ingredients or servings may have changed for recipes on the list
    return recipe(rid)


def known_ingredient_names():
    """Ingredient names used in recipes, most frequent first; per name (case ignored) its most used spelling."""
    counts = Counter()
    for row in q("SELECT ingredients FROM recipes"):
        counts.update(i["name"].strip() for i in json.loads(row["ingredients"]) if i.get("name", "").strip())
    best = {}
    for name, n in counts.most_common():
        best.setdefault(name.casefold(), name)
    return list(best.values())


class RecipeImportError(Exception):
    """Fetching or extracting failed; the message is German and meant for the user."""


def find_duplicate(url):
    """The saved recipe with the same link (normalized: www, Instagram /reel/ vs /p/ ...), or None."""
    key = importer.normalize_url(url)
    if not key:
        return None
    return next((r for r in q("SELECT id,title,source_url FROM recipes WHERE source_url IS NOT NULL ORDER BY id")
                 if importer.normalize_url(r["source_url"]) == key), None)


def import_and_store(url, caption=None, collection=DEFAULT_COLLECTION, images=None):
    """Import a link, pasted text or images and save the recipe; used by the import dialog and the share listener."""
    try:
        cookies, note = instagram_login(OPTS)
        r = importer.import_one(url, caption, cookies, cookie_note=note, known_names=known_ingredient_names(),
                                **({"images": images} if images else {}))
    except Exception as e:  # any fetch/LLM failure; importer messages are German
        raise RecipeImportError(str(e)) from e
    with tx() as c:
        rid = run(
            c, "INSERT INTO recipes(title,servings,collection,source_url,ingredients,steps,servings_guessed,facts) "
               "VALUES(?,?,?,?,?,?,?,?)",
            r["title"], r["servings"] or DEFAULT_SERVINGS, ensure_collection(c, collection), r.get("source_url") or url,
            json.dumps(r["ingredients"], ensure_ascii=False), json.dumps(r["steps"], ensure_ascii=False),
            int(not r["servings"]), facts_json(importer.facts_of(r)),
        )
    if r.get("thumbnail") and (img := importer.fetch_image(r["thumbnail"])):  # Instagram image URLs expire: keep a copy
        with open(f"{THUMBS}/{rid}.jpg", "wb") as out:
            out.write(img)
        q("UPDATE recipes SET thumbnail=? WHERE id=?", f"thumbs/{rid}.jpg", rid)
    try:  # values per ingredient for the calculated nutrition; the bulk fill catches up if this fails
        fill_estimates([{"id": rid, "ingredients": r["ingredients"]}])
    except Exception as e:
        logging.getLogger("meal_planner.facts").warning("ingredient values after import failed: %s", e)
    return {"id": rid, "title": r["title"], "warnings": r.get("warnings") or []}


def check_import(b: ImportIn):
    if not (b.url or b.caption or b.images):
        raise HTTPException(400, "Link, Beschreibungstext oder Foto nötig")
    if b.url and not b.force and (dup := find_duplicate(b.url)):
        raise HTTPException(409, f"Dieser Link ist schon als „{dup['title']}“ gespeichert.")


@app.post("/api/recipes/import")
def import_recipe(b: ImportIn):
    """Synchronous import (waits for the result); the UI uses the background jobs below."""
    check_import(b)
    try:
        return import_and_store(b.url, b.caption, b.collection, b.images)
    except RecipeImportError as e:
        raise HTTPException(422, str(e))


class ImportJobs:
    """Imports running in the background (decisions 0026, 0030): the dialog closes at once and the
    UI polls GET api/imports. Stored in import_jobs, so a restart doesn't lose finished results
    (running ones are marked failed at startup); finished jobs stay until dismissed or MAX_KEPT.
    Links shared from the Companion app run as jobs too (source "share")."""
    MAX_KEPT = 20

    def __init__(self):
        self.threads = []

    def create(self, url, source="app"):
        with tx() as c:
            jid = run(c, "INSERT INTO import_jobs(url,source,status) VALUES(?,?,'running')", url, source)
            run(c, "DELETE FROM import_jobs WHERE status<>'running' AND id NOT IN "
                   "(SELECT id FROM import_jobs WHERE status<>'running' ORDER BY id DESC LIMIT ?)", self.MAX_KEPT)
        return jid

    def finish(self, jid, do_import):
        """Run the import and record its outcome; returns the result or raises RecipeImportError."""
        try:
            r = do_import()
        except Exception as e:
            if not isinstance(e, RecipeImportError):
                logging.getLogger("meal_planner.import").exception("import failed")
                e = RecipeImportError(f"Unerwarteter Fehler: {e}")
            q("UPDATE import_jobs SET status='failed', error=? WHERE id=?", str(e), jid)
            raise e from None
        q("UPDATE import_jobs SET status='done', recipe_id=?, title=?, warnings=? WHERE id=?",
          r["id"], r["title"], json.dumps(r["warnings"], ensure_ascii=False), jid)
        return r

    def start(self, b: ImportIn):
        jid = self.create(b.url)

        def work():
            try:
                self.finish(jid, lambda: import_and_store(b.url, b.caption, b.collection, b.images))
            except RecipeImportError:
                pass  # recorded in the job
        t = threading.Thread(target=work, daemon=True)
        self.threads.append(t)
        t.start()
        return self.get(jid)

    def run_shared(self, url):
        """For the share listener (runs in a worker thread): import now, visible as a job."""
        return self.finish(self.create(url, "share"), lambda: import_and_store(url))

    @staticmethod
    def parse(j):
        j["warnings"] = json.loads(j["warnings"] or "[]")
        return j

    def get(self, jid):
        return self.parse(q("SELECT * FROM import_jobs WHERE id=?", jid)[0])

    def list(self):
        return [self.parse(j) for j in q("SELECT * FROM import_jobs ORDER BY id DESC")]

    def dismiss(self, jid):
        q("DELETE FROM import_jobs WHERE id=? AND status<>'running'", jid)

    def join(self):
        """Wait for all started jobs (tests)."""
        for t in list(self.threads):
            t.join(10)


import_jobs = ImportJobs()


# --- Times and nutrition for saved recipes (decision 0033) ------------------------------------

def determine_facts(r):
    """Ask the model for a saved recipe's times and nutrition. For a recipe web page its recipe data
    (often with times and nutrition) goes along; Instagram isn't fetched again (slow, often blocked)."""
    page = None
    url = r.get("source_url")
    if url and not importer.is_instagram(url):
        try:
            web = importer.fetch_web(url)
            page = web["caption"] if web.get("method") == "schema.org" else None
        except Exception:  # page gone or blocked: estimate from the recipe alone
            pass
    facts = importer.facts_of(importer.estimate_facts(r, page))
    if not facts:
        raise RuntimeError("Das Modell hat keine Werte geliefert.")
    q("UPDATE recipes SET facts=? WHERE id=?", facts_json(facts), r["id"])
    try:
        fill_estimates([r])
    except Exception as e:  # the times and the whole-dish values are saved; the bulk fill catches up
        logging.getLogger("meal_planner.facts").warning("ingredient values for recipe %s failed: %s", r["id"], e)
    return facts


@app.post("/api/recipes/{rid}/facts")
def fill_recipe_facts(rid: int):
    """Determine (again) the times and nutrition of one recipe; takes a few seconds."""
    r = recipe(rid)
    try:
        return {"id": rid, "facts": determine_facts(r)}
    except Exception as e:
        raise HTTPException(502, f"Zeiten und Nährwerte konnten nicht ermittelt werden: {e}") from e


class FactsFiller:
    """Fills in times and nutrition for all recipes without, one after the other, in a thread."""
    STOP_AFTER = 3  # failures in a row (no API key, no credit): stop instead of trying every recipe

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"running": False, "done": 0, "failed": 0, "total": 0, "error": None}
        self.thread = None

    @staticmethod
    def incomplete():
        """Ids of recipes without times/nutrition or with ingredients that have no values yet, newest first."""
        rows = [parse_recipe(r) for r in q("SELECT * FROM recipes ORDER BY id DESC")]
        values = known_values()
        return [r["id"] for r in rows if r["facts"] is None or needs_estimates(r, *values)]

    def status(self):
        missing = len(self.incomplete())
        with self.lock:
            return {**self.state, "missing": missing}

    def start(self):
        with self.lock:
            if self.state["running"]:
                return
            ids = self.incomplete()
            self.state = {"running": bool(ids), "done": 0, "failed": 0, "total": len(ids), "error": None}
            if ids:
                self.thread = threading.Thread(target=self.run, args=(ids,), daemon=True)
                self.thread.start()

    def run(self, ids):
        in_a_row = 0
        for rid in ids:
            rows = q("SELECT * FROM recipes WHERE id=?", rid)  # deleted meanwhile
            try:
                if rows:
                    r = parse_recipe(rows[0])
                    if r["facts"] is None:
                        determine_facts(r)  # fills the ingredient values too
                    else:
                        fill_estimates([r])
                in_a_row = 0
                with self.lock:
                    self.state["done"] += 1
            except Exception as e:
                in_a_row += 1
                logging.getLogger("meal_planner.facts").warning("times/nutrition for recipe %s failed: %s", rid, e)
                with self.lock:
                    self.state["failed"] += 1
                    self.state["error"] = str(e)
                if in_a_row >= self.STOP_AFTER:
                    break
        with self.lock:
            self.state["running"] = False

    def join(self):
        """Wait for the run (tests)."""
        if self.thread:
            self.thread.join(30)


facts_filler = FactsFiller()


@app.get("/api/facts")
def facts_status():
    """{missing, running, done, failed, total, error}: recipes without times/nutrition and the fill run."""
    return facts_filler.status()


@app.post("/api/facts")
def fill_all_facts():
    facts_filler.start()
    return facts_filler.status()


# --- Products and nutrition from ingredients (decision 0034) -----------------------------------

ESTIMATE_BATCH = 40  # ingredient names per model call


def product_out(p):
    p = dict(p)
    p["portions"] = json.loads(p.get("portions") or "[]")
    return p


def known_values():
    """(products, estimates) by casefolded ingredient name: the linked products and the generic values.
    The products are the Ernährungstagebuch's once they moved there (decision 0042)."""
    tracker = in_tracker()
    with tx() as c:
        if tracker:
            links = run(c, "SELECT key, product_id FROM tracker_products")
        else:
            linked = run(c, "SELECT l.key, p.* FROM ingredient_products l JOIN products p ON p.id = l.product_id")
        estimates = run(c, "SELECT * FROM ingredient_estimates")
    if tracker:
        found = tracker_products.get()
        prods = {l["key"]: found[l["product_id"]] for l in links if l["product_id"] in found}
    else:
        prods = {p.pop("key"): product_out(p) for p in linked}
    ests = {e["key"]: {**e, "unit_grams": json.loads(e["unit_grams"] or "{}")} for e in estimates}
    return prods, ests


def needs_estimates(r, prods, ests):
    """{key: {name, units}} for ingredients of a recipe that still lack generic values or a weight for their unit."""
    need = {}
    for i in r["ingredients"]:
        name = (i.get("name") or "").strip()
        if not name or i.get("amount") is None:
            continue
        key, unit = name.casefold(), i.get("unit") or "Stk."
        product, estimate = prods.get(key), ests.get(key)
        has_values = (product and product.get("kcal") is not None) or estimate
        weighed = (unit not in products.COUNTED or products.ingredient_grams(i, product) is not None
                   or (estimate and unit in estimate["unit_grams"]))
        if not has_values or not weighed:
            entry = need.setdefault(key, {"name": name, "units": set()})
            if unit in products.COUNTED:
                entry["units"].add(unit)
    return need


def fill_estimates(recipes):
    """Ask the model for generic values of the ingredients of these recipes that have none yet. A name or unit
    the model leaves open is stored as unknown, so it isn't asked for again."""
    prods, ests = known_values()
    need = {}
    for r in recipes:
        for key, e in needs_estimates(r, prods, ests).items():
            need.setdefault(key, {"name": e["name"], "units": set()})["units"] |= e["units"]
    items = [{"name": e["name"], "units": sorted(e["units"])} for e in need.values()]
    for start in range(0, len(items), ESTIMATE_BATCH):
        batch = items[start:start + ESTIMATE_BATCH]
        answer = importer.estimate_ingredients(batch)
        with tx() as c:
            for item in batch:
                key = item["name"].casefold()
                old, new = ests.get(key), answer.get(key) or {}
                unit_grams = {**(old or {}).get("unit_grams", {}), **dict.fromkeys(item["units"]), **new.get("unit_grams", {})}
                values = {k: new.get(k) if new else (old or {}).get(k) for k in products.MACROS}
                run(c, "INSERT OR REPLACE INTO ingredient_estimates(key,name,kcal,protein,carbs,fat,unit_grams) "
                       "VALUES(?,?,?,?,?,?,?)", key, item["name"], *values.values(), json.dumps(unit_grams, ensure_ascii=False))
    return len(items)


def with_nutrition(r, known=None):
    """Adds the linked product to each ingredient and r["nutrition"]: the values per serving to show.
    Calculated from the ingredients when a product of the household is involved, or when there are no other
    values, or when the other values are only the model's whole-dish guess and every ingredient could be counted.
    Otherwise the values of the source (or typed in) stay. basis: ingredients, source or estimate.
    known: known_values(), when it is called for many recipes."""
    prods, ests = known or known_values()
    for i in r["ingredients"]:
        p = prods.get((i.get("name") or "").strip().casefold())
        i["product"] = {k: p[k] for k in ("id", "name", "brand", "image")} if p else None
    calc = products.recipe_nutrition(r, prods, ests)
    facts = r.get("facts") or {}
    given = facts.get("nutrition") if facts.get("nutrition") and any(v is not None for v in facts["nutrition"].values()) else None
    if calc and (calc["products"] or not given or (facts.get("nutrition_estimated") and not calc["missing"])):
        r["nutrition"] = {**calc, "basis": "ingredients"}
    elif given:
        r["nutrition"] = {**given, "basis": "estimate" if facts.get("nutrition_estimated") else "source"}
    else:
        r["nutrition"] = None
    return r


class PortionIn(BaseModel):
    name: RequiredText
    grams: float = Field(gt=0, le=10000)


Per100 = Annotated[float, Field(ge=0, le=100)]


class ProductIn(BaseModel):
    """A product with its values per 100 g (or 100 ml). image_url: picture to download (Open Food Facts);
    photo: own picture as base64 JPEG; neither: the picture stays as it is."""
    ean: str | None = None
    name: RequiredText
    brand: Text | None = None
    quantity: Text | None = None
    package_grams: float | None = Field(None, gt=0, le=100000)
    piece_grams: float | None = Field(None, gt=0, le=100000)
    kcal: float | None = Field(None, ge=0, le=1000)
    protein: Per100 | None = None
    carbs: Per100 | None = None
    fat: Per100 | None = None
    saturated_fat: Per100 | None = None
    sugar: Per100 | None = None
    fiber: Per100 | None = None
    salt: Per100 | None = None
    portions: list[PortionIn] = Field(default_factory=list, max_length=10)
    source: Literal["openfoodfacts", "photo", "manual"] = "manual"
    image_url: str | None = None
    photo: Annotated[str, StringConstraints(max_length=8_000_000)] | None = None

    @field_validator("ean")
    @classmethod
    def check_ean(cls, v):
        v = "".join((v or "").split()) or None
        if v and not products.valid_ean(v):
            raise ValueError("invalid EAN")
        return v

    @field_validator("brand", "quantity")
    @classmethod
    def empty_is_none(cls, v):
        return v or None


PRODUCT_COLUMNS = ("ean", "name", "brand", "quantity", "package_grams", "piece_grams", *products.NUTRIENTS)
IMAGE_HOSTS = ("openfoodfacts.org", "openfoodfacts.net")  # pictures are only downloaded from there


def product_values(b: ProductIn):
    v = b.model_dump()
    return [round(v[k], 1) if isinstance(v[k], float) else v[k] for k in PRODUCT_COLUMNS]


def jpeg_of(b: ProductIn):
    """The picture to store: the own photo, else the downloaded image_url; None if there is none (or it fails)."""
    if b.photo:
        try:
            data = base64.b64decode(b.photo, validate=True)
        except ValueError:
            raise HTTPException(415, "Das Foto muss ein JPEG-Bild sein.") from None
        if not data.startswith(b"\xff\xd8\xff"):
            raise HTTPException(415, "Das Foto muss ein JPEG-Bild sein.")
        if len(data) > PHOTO_MAX_BYTES:
            raise HTTPException(413, "Das Foto ist zu groß (höchstens 5 MB).")
        return data
    return off_image(b.image_url)


def off_image(image_url):
    """A product picture from Open Food Facts: only from its hosts, no redirects, at most 5 MB, JPEG
    (decision 0044). None if it can't be had; the product is then saved without picture."""
    url = urlparse(image_url or "")
    host = (url.hostname or "").lower()
    if url.scheme != "https" or not any(host == h or host.endswith("." + h) for h in IMAGE_HOSTS):
        return None
    data = bytearray()
    try:
        with requests.get(image_url, timeout=20, headers={"User-Agent": products.USER_AGENT},
                          allow_redirects=False, stream=True) as img:
            if img.status_code != 200:
                return None
            for chunk in img.iter_content(65536):
                data += chunk
                if len(data) > PHOTO_MAX_BYTES:
                    return None
    except requests.RequestException:
        return None
    return bytes(data) if data.startswith(b"\xff\xd8\xff") else None


def store_product_image(c, pid, data):
    if data:
        with open(f"{THUMBS}/p{pid}.jpg", "wb") as f:
            f.write(data)
        run(c, "UPDATE products SET image=? WHERE id=?", f"thumbs/p{pid}.jpg?v={time.time_ns() // 1_000_000}", pid)


# --- Products in the Ernährungstagebuch (decision 0042) ----------------------------------------------
# Once both add-ons are installed, the products live in the Ernährungstagebuch: the own ones move there
# once (with their links), the product endpoints below pass on to it, and the links point to its ids
# (tracker_products). Reading photos stays here (the Essensplaner has the API key). Without it, or while
# it isn't installed, the own products are used as before.

MOVE_BATCH = 20  # products per call (with their pictures)
MOVE_RETRY = 600  # seconds after a failed move before it is tried again


def setting(key):
    rows = q("SELECT value FROM settings WHERE key=?", key)
    return rows[0]["value"] if rows else None


def tracker_product(p):
    """A product of the Ernährungstagebuch, its picture through this add-on (the browser reaches only this one)."""
    image = p.get("image") or ""
    return {**p, "image": "tracker/" + image if image.startswith("thumbs/") else p.get("image")}


class TrackerProducts:
    """The Ernährungstagebuch's products by id, for recipe nutrition; asked again after TTL seconds or a change.
    If it doesn't answer, the last list is used (empty before the first)."""
    TTL = 30

    def __init__(self):
        self.lock = threading.Lock()
        self.items, self.at = {}, None

    def get(self):
        with self.lock:
            if self.at is None or time.monotonic() - self.at > self.TTL:
                try:
                    r = TRACKER.call("GET", "/api/link/products")
                    r.raise_for_status()
                    self.items = {p["id"]: tracker_product(p) for p in r.json()}
                except (link.Unavailable, requests.RequestException, ValueError) as e:
                    logging.getLogger("meal_planner.link").warning("products of the Ernährungstagebuch: %s", e)
                self.at = time.monotonic()
            return self.items

    def changed(self):
        with self.lock:
            self.at = None


tracker_products = TrackerProducts()
move_lock = threading.Lock()
move_failed = {"at": None}


def move_products():
    """Moves the own products to the Ernährungstagebuch, once: same EAN (or name and brand) there means the
    one there is used. The links go along; the own products and their links stay as they were."""
    with move_lock:
        if setting("products_moved"):
            return
        own = q("SELECT * FROM products ORDER BY id")
        ids = {}
        for start in range(0, len(own), MOVE_BATCH):
            body = []
            for p in own[start:start + MOVE_BATCH]:
                path, photo = f"{THUMBS}/p{p['id']}.jpg", None
                if p["image"] and os.path.isfile(path):
                    with open(path, "rb") as f:
                        photo = base64.b64encode(f.read()).decode()
                body.append({**{k: p[k] for k in PRODUCT_COLUMNS}, "portions": json.loads(p["portions"] or "[]"),
                             "source": p["source"] or "manual", "ref": p["id"], "photo": photo})
            r = TRACKER.call("POST", "/api/link/products/import", json={"products": body}, timeout=60)
            r.raise_for_status()
            ids |= r.json()["ids"]
        with tx() as c:
            for l in run(c, "SELECT * FROM ingredient_products"):
                if str(l["product_id"]) in ids:
                    run(c, "INSERT OR REPLACE INTO tracker_products(key,name,product_id) VALUES(?,?,?)",
                        l["key"], l["name"], ids[str(l["product_id"])])
            run(c, "INSERT OR REPLACE INTO settings(key,value) VALUES('products_moved',?)", date.today().isoformat())
        tracker_products.changed()
        logging.getLogger("meal_planner.link").info("%d products moved to the Ernährungstagebuch", len(own))


def in_tracker():
    """True if the products live in the Ernährungstagebuch: it is installed and running, and the own
    products moved there (now, the first time)."""
    if not TRACKER.available():
        return False
    if setting("products_moved"):
        return True
    if move_failed["at"] and time.monotonic() - move_failed["at"] < MOVE_RETRY:
        return False
    try:
        move_products()
        return True
    except (link.Unavailable, requests.RequestException, ValueError, KeyError) as e:
        logging.getLogger("meal_planner.link").warning("moving the products to the Ernährungstagebuch failed: %s", e)
        move_failed["at"] = time.monotonic()
        return False


def tracker_json(method, path, request=None, **kwargs):
    """A call to the Ernährungstagebuch; its errors (German) are passed on."""
    try:
        r = TRACKER.call(method, path, request=request, **kwargs)
    except link.Unavailable:
        raise HTTPException(424, "Das Ernährungstagebuch ist gerade nicht erreichbar.") from None
    if not r.ok:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = None
        raise HTTPException(r.status_code, detail or "Das Ernährungstagebuch hat die Anfrage abgelehnt.")
    return r.json()


def with_links(p, tracker):
    table = "tracker_products" if tracker else "ingredient_products"
    p["ingredients"] = [r["name"] for r in q(f"SELECT name FROM {table} WHERE product_id=? ORDER BY name", p["id"])]
    return p


def get_product(pid, request=None):
    if in_tracker():
        return with_links(tracker_product(tracker_json("GET", f"/api/link/products/{pid}", request)), True)
    rows = q("SELECT * FROM products WHERE id=?", pid)
    if not rows:
        raise HTTPException(404, "Produkt nicht gefunden")
    return with_links(product_out(rows[0]), False)


@app.get("/tracker/thumbs/{name}")
def tracker_thumb(name: Annotated[str, Path(pattern=r"^[A-Za-z0-9._-]{1,100}$")]):
    """Pictures of the Ernährungstagebuch's products."""
    try:
        r = TRACKER.call("GET", f"/thumbs/{name}")
    except link.Unavailable:
        raise HTTPException(404, "Bild nicht gefunden") from None
    if not r.ok:
        raise HTTPException(404, "Bild nicht gefunden")
    return Response(r.content, media_type=r.headers.get("content-type", "image/jpeg"))


def duplicate_ean(c, ean, pid=None):
    if ean and (dup := run(c, "SELECT id, name FROM products WHERE ean=? AND id IS NOT ?", ean, pid)):
        raise HTTPException(409, f"Dieses Produkt ist schon gespeichert: „{dup[0]['name']}“.")


def local_products():
    """The own products by name, each with the ingredient names it is linked to."""
    links = {}
    for row in q("SELECT name, product_id FROM ingredient_products ORDER BY name"):
        links.setdefault(row["product_id"], []).append(row["name"])
    return [{**product_out(p), "ingredients": links.get(p["id"], [])}
            for p in q("SELECT * FROM products ORDER BY name COLLATE NOCASE, brand COLLATE NOCASE")]


@app.get("/api/products")
def list_products(request: Request):
    """The products by name, each with the ingredient names it is linked to (the Ernährungstagebuch's,
    once they live there)."""
    if not in_tracker():
        return local_products()
    links = {}
    for row in q("SELECT name, product_id FROM tracker_products ORDER BY name"):
        links.setdefault(row["product_id"], []).append(row["name"])
    return [{**tracker_product(p), "ingredients": links.get(p["id"], [])} for p in tracker_json("GET", "/api/link/products", request)]


@app.get("/api/products/lookup")
def lookup_product(ean: str, request: Request):
    """A scanned EAN: the own product ({product}), else a draft from Open Food Facts ({draft}), else 404."""
    ean = "".join(ean.split())
    if not products.valid_ean(ean):
        raise HTTPException(400, "Ungültige EAN-Nummer. Bitte die Ziffern unter dem Strichcode prüfen.")
    if in_tracker():
        found = tracker_json("GET", "/api/link/products/lookup", request, params={"ean": ean}, timeout=20)
        if "product" in found:
            found["product"] = with_links(tracker_product(found["product"]), True)
        return found
    if own := q("SELECT id FROM products WHERE ean=?", ean):
        return {"product": get_product(own[0]["id"])}
    try:
        draft = products.lookup_off(ean)
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    if not draft:
        raise HTTPException(404, "Produkt nicht gefunden")
    return {"draft": draft}


class ProductPhotosIn(BaseModel):
    images: list[Annotated[str, StringConstraints(max_length=4_000_000)]] = Field(min_length=1, max_length=2)


@app.post("/api/products/read")
def read_product_photos(b: ProductPhotosIn):
    """Photos of the front and the nutrition table -> a draft (not saved); takes a few seconds."""
    try:
        d = importer.read_product(b.images)
    except Exception as e:
        raise HTTPException(502, f"Die Fotos konnten nicht gelesen werden: {e}") from e
    if not d.get("found") or not (d.get("name") or "").strip():
        raise HTTPException(422, "Auf den Fotos ist kein Produkt zu erkennen.")
    return {"draft": {"ean": None, "name": d["name"].strip()[:200], "brand": (d.get("brand") or "").strip()[:200] or None,
                      "quantity": (d.get("quantity") or "").strip()[:200] or None,
                      "package_grams": products.number(d.get("package_grams"), 100000), "piece_grams": None,
                      "portions": [], "image_url": None, "source": "photo", **products.nutrients_of(d)}}


class BarcodePhotoIn(BaseModel):
    image: Annotated[str, StringConstraints(max_length=4_000_000)]


@app.post("/api/products/barcode")
def read_barcode_photo(b: BarcodePhotoIn):
    """Digits of a barcode on a photo, for phones whose browser can't decode barcodes itself."""
    try:
        code = importer.read_barcode(b.image)
    except Exception as e:
        raise HTTPException(502, f"Das Foto konnte nicht gelesen werden: {e}") from e
    if not code or not products.valid_ean(code):
        raise HTTPException(422, "Kein Strichcode zu erkennen. Bitte die Nummer eintippen.")
    return {"ean": code}


@app.post("/api/products")
def create_product(b: ProductIn, request: Request):
    if in_tracker():
        made = tracker_json("POST", "/api/link/products", request, json=b.model_dump(), timeout=30)
        tracker_products.changed()
        return with_links(tracker_product(made), True)
    data = jpeg_of(b)
    with tx() as c:
        duplicate_ean(c, b.ean)
        pid = run(c, f"INSERT INTO products({','.join(PRODUCT_COLUMNS)},portions,source,created) "
                     f"VALUES({','.join('?' * (len(PRODUCT_COLUMNS) + 3))})", *product_values(b),
                  json.dumps([p.model_dump() for p in b.portions], ensure_ascii=False), b.source, date.today().isoformat())
        store_product_image(c, pid, data)
    return get_product(pid)


@app.get("/api/products/{pid}")
def product(pid: int, request: Request):
    return get_product(pid, request)


@app.put("/api/products/{pid}")
def update_product(pid: int, b: ProductIn, request: Request):
    if in_tracker():
        changed = tracker_json("PUT", f"/api/link/products/{pid}", request, json=b.model_dump(), timeout=30)
        tracker_products.changed()
        return with_links(tracker_product(changed), True)
    get_product(pid)
    data = jpeg_of(b)
    with tx() as c:
        duplicate_ean(c, b.ean, pid)
        run(c, f"UPDATE products SET {','.join(k + '=?' for k in PRODUCT_COLUMNS)},portions=?,source=? WHERE id=?",
            *product_values(b), json.dumps([p.model_dump() for p in b.portions], ensure_ascii=False), b.source, pid)
        store_product_image(c, pid, data)
    return get_product(pid)


@app.delete("/api/products/{pid}")
def delete_product(pid: int, request: Request):
    """Delete a product; ingredients linked to it go back to the generic values. In the Ernährungstagebuch
    it is deleted for everyone there too (diary entries keep their values)."""
    if in_tracker():
        tracker_json("DELETE", f"/api/link/products/{pid}", request)
        q("DELETE FROM tracker_products WHERE product_id=?", pid)
        tracker_products.changed()
        return {"ok": True}
    with tx() as c:
        if not c.execute("DELETE FROM products WHERE id=?", (pid,)).rowcount:
            raise HTTPException(404, "Produkt nicht gefunden")
        run(c, "DELETE FROM ingredient_products WHERE product_id=?", pid)
    try:
        os.remove(f"{THUMBS}/p{pid}.jpg")
    except OSError:
        pass
    return {"ok": True}


class ProductLinkIn(BaseModel):
    name: IngredientName
    product_id: int | None = None  # None removes the link


@app.put("/api/ingredients/product")
def link_product(b: ProductLinkIn, request: Request):
    """The product the household uses for an ingredient name, in every recipe (case ignored)."""
    if in_tracker():
        if b.product_id is None:
            q("DELETE FROM tracker_products WHERE key=?", b.name.casefold())
        else:
            tracker_json("GET", f"/api/link/products/{b.product_id}", request)  # 404 if it isn't there
            q("INSERT OR REPLACE INTO tracker_products(key,name,product_id) VALUES(?,?,?)", b.name.casefold(), b.name, b.product_id)
        return {"name": b.name, "product_id": b.product_id}
    with tx() as c:
        if b.product_id is None:
            run(c, "DELETE FROM ingredient_products WHERE key=?", b.name.casefold())
        else:
            if not run(c, "SELECT id FROM products WHERE id=?", b.product_id):
                raise HTTPException(404, "Produkt nicht gefunden")
            run(c, "INSERT OR REPLACE INTO ingredient_products(key,name,product_id) VALUES(?,?,?)",
                b.name.casefold(), b.name, b.product_id)
    return {"name": b.name, "product_id": b.product_id}


# --- Recipes for the Ernährungstagebuch, "Gegessen?" (decision 0042) ---------------------------------

def link_recipe_out(r):
    return {k: r.get(k) for k in ("id", "title", "servings", "thumbnail", "collection", "nutrition")}


@app.get("/api/link/recipes")
def link_recipes():
    """For the Ernährungstagebuch: the recipes whose kcal per serving are known, with their nutrition."""
    known = known_values()
    found = [with_nutrition(parse_recipe(r), known) for r in q("SELECT * FROM recipes ORDER BY title COLLATE NOCASE")]
    return [link_recipe_out(r) for r in found if r["nutrition"] and r["nutrition"].get("kcal") is not None]


@app.get("/api/link/recipes/{rid}")
def link_recipe(rid: int):
    r = recipe(rid)
    if not r["nutrition"] or r["nutrition"].get("kcal") is None:
        raise HTTPException(404, f"Für „{r['title']}“ sind keine kcal bekannt.")
    return link_recipe_out(r)


@app.get("/api/tracker")
def tracker_status():
    """linked: the Ernährungstagebuch is installed and running."""
    return {"linked": TRACKER.available()}


@app.get("/api/tracker/eaten")
def tracker_eaten(request: Request, start: date, days: Annotated[int, Query(ge=1, le=62)] = 7):
    """{linked, eaten: {plan id: diary entry id}}: the plan entries in range the person recorded as eaten."""
    if not TRACKER.available():
        return {"linked": False, "eaten": {}}
    plans = ",".join(str(p["id"]) for p in plan_rows(start, days))
    try:
        return {"linked": True, "eaten": tracker_json("GET", "/api/link/eaten", request, params={"plans": plans}) if plans else {}}
    except HTTPException:
        return {"linked": True, "eaten": {}}  # it doesn't answer: the planner shows no marks


class EatenIn(BaseModel):
    """A planned meal (plan_id) or, from the cooking mode, a recipe (recipe_id) eaten today. kcal: per
    portion, for a meal without known values (asked in the app)."""
    plan_id: int | None = None
    recipe_id: int | None = None
    kcal: float | None = Field(None, ge=0, le=20000)


@app.post("/api/tracker/eaten")
def tracker_record(b: EatenIn, request: Request):
    """Records one portion in the Ernährungstagebuch, for the HA user who taps it; returns the diary entry."""
    if b.plan_id is not None:
        rows = q("SELECT p.day, p.meal, p.recipe_id, coalesce(r.title,p.title) title FROM plan p "
                 "LEFT JOIN recipes r ON r.id=p.recipe_id WHERE p.id=?", b.plan_id)
        if not rows:
            raise HTTPException(404, "Planeintrag nicht gefunden")
        day, meal, rid, title = rows[0]["day"], rows[0]["meal"], rows[0]["recipe_id"], rows[0]["title"]
    elif b.recipe_id is not None:
        day, meal, rid, title = date.today().isoformat(), None, b.recipe_id, None
    else:
        raise HTTPException(400, "Bitte einen Planeintrag oder ein Rezept angeben.")
    values, thumbnail = {}, None
    if rid is not None:
        r = recipe(rid)
        title, thumbnail, n = r["title"], r["thumbnail"], r["nutrition"] or {}
        if n.get("kcal") is not None:
            values = {k: n.get(k) for k in products.MACROS}
    if not values:
        if b.kcal is None:
            raise HTTPException(409, f"Für „{title}“ sind keine kcal bekannt.")
        values = {"kcal": b.kcal}
    body = {"plan_id": b.plan_id, "recipe_id": rid, "day": day, "meal": meal, "name": title, "thumbnail": thumbnail,
            "portions": 1, **values}
    return tracker_json("POST", "/api/link/eaten", request, json=body)


@app.delete("/api/tracker/entries/{eid}")
def tracker_undo(eid: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{8,64}$")], request: Request):
    """Takes a recorded meal out of the diary again."""
    return tracker_json("DELETE", f"/api/link/entries/{eid}", request)


@app.post("/api/imports")
def start_import(b: ImportIn):
    check_import(b)
    return import_jobs.start(b)


@app.get("/api/imports")
def list_imports():
    return import_jobs.list()


@app.delete("/api/imports/{jid}")
def dismiss_import(jid: int):
    import_jobs.dismiss(jid)
    return {"ok": True}


@app.get("/api/recipes/{rid}")
def recipe(rid: int):
    """One recipe; its ingredients carry the linked product, nutrition is the value to show (decision 0034)."""
    r = q("SELECT * FROM recipes WHERE id=?", rid)
    if not r:
        raise HTTPException(404, "Rezept nicht gefunden")
    return with_nutrition(parse_recipe(r[0]))


class NotesIn(BaseModel):
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


@app.put("/api/recipes/{rid}/notes")
def set_notes(rid: int, b: NotesIn):
    """The household's own notes ("nächstes Mal weniger Salz"); kept apart from the editor like the rating."""
    with tx() as c:
        if not c.execute("UPDATE recipes SET notes=? WHERE id=?", (b.notes or None, rid)).rowcount:
            raise HTTPException(404, "Rezept nicht gefunden")
    return {"id": rid, "notes": b.notes or None}


class RatingIn(BaseModel):
    rating: int | None = Field(None, ge=1, le=5)  # None removes the rating


@app.put("/api/recipes/{rid}/rating")
def rate_recipe(rid: int, b: RatingIn):
    """Set the household's 1-5 star rating; kept separate so the editor doesn't overwrite it."""
    with tx() as c:
        if not c.execute("UPDATE recipes SET rating=? WHERE id=?", (b.rating, rid)).rowcount:
            raise HTTPException(404, "Rezept nicht gefunden")
    return {"id": rid, "rating": b.rating}


PHOTO_MAX_BYTES = 5 * 1024 * 1024


@app.put("/api/recipes/{rid}/photo")
async def set_photo(rid: int, request: Request):
    """Own photo for a recipe: the raw JPEG as body (the frontend scales and converts it).
    Replaces the imported picture. The ?v= in the stored URL makes phones load the new file."""
    if not q("SELECT id FROM recipes WHERE id=?", rid):
        raise HTTPException(404, "Rezept nicht gefunden")
    data = await request.body()
    if len(data) > PHOTO_MAX_BYTES:
        raise HTTPException(413, "Das Foto ist zu groß (höchstens 5 MB).")
    if not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(415, "Das Foto muss ein JPEG-Bild sein.")
    tmp = f"{THUMBS}/{rid}.jpg.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, f"{THUMBS}/{rid}.jpg")
    url = f"thumbs/{rid}.jpg?v={time.time_ns() // 1_000_000}"
    q("UPDATE recipes SET thumbnail=? WHERE id=?", url, rid)
    return {"thumbnail": url}


@app.delete("/api/recipes/{rid}/photo")
def del_photo(rid: int):
    if not q("SELECT id FROM recipes WHERE id=?", rid):
        raise HTTPException(404, "Rezept nicht gefunden")
    q("UPDATE recipes SET thumbnail=NULL WHERE id=?", rid)
    try:
        os.remove(f"{THUMBS}/{rid}.jpg")
    except OSError:
        pass
    return {"thumbnail": None}


@app.delete("/api/recipes/{rid}")
def del_recipe(rid: int):
    with tx() as c:
        run(c, "DELETE FROM shopping_recipes WHERE recipe_id=?", rid)
        run(c, "DELETE FROM plan WHERE recipe_id=?", rid)
        run(c, "DELETE FROM recipes WHERE id=?", rid)
        rebuild_list(c)
    try:
        os.remove(f"{THUMBS}/{rid}.jpg")
    except OSError:
        pass
    return {"ok": True}


# --- Collections ---------------------------------------------------------------

class CollectionIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def get_collection(c, cid):
    row = run(c, "SELECT id,name FROM collections WHERE id=?", cid)
    if not row:
        raise HTTPException(404, "Sammlung nicht gefunden")
    if row[0]["name"].casefold() == DEFAULT_COLLECTION.casefold():
        raise HTTPException(400, f"„{DEFAULT_COLLECTION}“ kann nicht geändert werden")
    return row[0]


@app.get("/api/collections")
def collections():
    """Collections with recipe count and up to 3 newest thumbnails; the default first, then by creation.
    An empty default collection is left out."""
    with tx() as c:
        cols = run(c, "SELECT c.id, c.name, COUNT(r.id) count FROM collections c "
                      "LEFT JOIN recipes r ON c.name = r.collection GROUP BY c.id "
                      "ORDER BY c.name <> ?, c.id", DEFAULT_COLLECTION)
        thumbs = run(c, "SELECT collection, thumbnail FROM recipes WHERE thumbnail IS NOT NULL ORDER BY id DESC")
    by_name = {}
    for t in thumbs:
        by_name.setdefault((t["collection"] or "").casefold(), []).append(t["thumbnail"])
    return [{**col, "thumbs": by_name.get(col["name"].casefold(), [])[:3]} for col in cols
            if col["count"] or col["name"].casefold() != DEFAULT_COLLECTION.casefold()]


@app.post("/api/collections")
def create_collection(b: CollectionIn):
    with tx(immediate=True) as c:
        if dup := run(c, "SELECT name FROM collections WHERE name=?", b.name):
            raise HTTPException(409, f"Die Sammlung „{dup[0]['name']}“ gibt es schon")
        cid = run(c, "INSERT INTO collections(name) VALUES(?)", b.name)
    return {"id": cid, "name": b.name}


@app.put("/api/collections/{cid}")
def rename_collection(cid: int, b: CollectionIn):
    """Rename and move its recipes along; a case-only rename of the same collection is allowed."""
    with tx() as c:
        old = get_collection(c, cid)
        if dup := run(c, "SELECT name FROM collections WHERE name=? AND id<>?", b.name, cid):
            raise HTTPException(409, f"Die Sammlung „{dup[0]['name']}“ gibt es schon")
        run(c, "UPDATE collections SET name=? WHERE id=?", b.name, cid)
        run(c, "UPDATE recipes SET collection=? WHERE collection=? COLLATE NOCASE", b.name, old["name"])
    return {"id": cid, "name": b.name}


@app.delete("/api/collections/{cid}")
def delete_collection(cid: int):
    """Delete a collection; its recipes move to the default collection."""
    with tx() as c:
        old = get_collection(c, cid)
        target = ensure_collection(c, DEFAULT_COLLECTION)
        moved = c.execute("UPDATE recipes SET collection=? WHERE collection=? COLLATE NOCASE",
                          (target, old["name"])).rowcount
        run(c, "DELETE FROM collections WHERE id=?", cid)
    return {"moved": moved}


# --- Ingredients (decision 0016) -----------------------------------------------

class MergeIn(BaseModel):
    names: Annotated[list[IngredientName], Field(min_length=1)]
    target: IngredientName


def recipe_ingredients(c):
    """(recipe id, parsed ingredient list) of every recipe."""
    return [(r["id"], json.loads(r["ingredients"])) for r in run(c, "SELECT id, ingredients FROM recipes")]


@app.get("/api/ingredients")
def ingredients():
    """Ingredient names over all recipes, case ignored: most used spelling, number of recipes, main category."""
    names, recipes, categories = {}, {}, {}
    with tx() as c:
        rows = recipe_ingredients(c)
    for rid, ings in rows:
        for i in ings:
            name = (i.get("name") or "").strip()
            if not name:
                continue
            key = name.casefold()
            names.setdefault(key, Counter())[name] += 1
            recipes.setdefault(key, set()).add(rid)
            categories.setdefault(key, Counter())[i.get("category") or "Sonstiges"] += 1
    return [{"name": names[k].most_common(1)[0][0], "recipes": len(recipes[k]),
             "category": categories[k].most_common(1)[0][0]} for k in names]


@app.get("/api/ingredients/suggestions")
def ingredient_suggestions():
    """Groups of names that are probably the same ingredient, for the ingredients page."""
    return similar.suggestions(ingredients())


@app.post("/api/ingredients/merge")
def merge_ingredients(b: MergeIn):
    """Rename all given ingredients (case ignored) to target in every recipe, e.g. "Knoblauchzehen" → "Knoblauch".

    The merged ingredients take the category most used for them and the target. A name that is the target
    plus a variant ("Schmelzkäse light" → "Schmelzkäse") keeps the variant as note.
    """
    keys = {n.casefold() for n in b.names}
    target_key = b.target.casefold()
    with tx() as c:
        rows = recipe_ingredients(c)
        affected = [i for _, ings in rows for i in ings if (i.get("name") or "").strip().casefold() in keys | {target_key}]
        if not any((i["name"].strip().casefold() in keys) for i in affected):
            raise HTTPException(404, "Zutat nicht gefunden")
        category = Counter(i.get("category") or "Sonstiges" for i in affected).most_common(1)[0][0]
        changed = 0
        for rid, ings in rows:
            hit = False
            for i in ings:
                name = (i.get("name") or "").strip()
                if name.casefold() not in keys | {target_key}:
                    continue
                if name.casefold().startswith(target_key + " ") and name.casefold() != target_key:
                    variant = " ".join(name.split()[len(b.target.split()):])  # casefold may change length
                    i["note"] = f"{variant}, {i['note']}" if i.get("note") else variant
                i["name"], i["category"] = b.target, category
                hit = True
            if hit:
                run(c, "UPDATE recipes SET ingredients=? WHERE id=?", json.dumps(ings, ensure_ascii=False), rid)
                changed += 1
        # A product linked to one of the merged names now belongs to the target (if it has none); the same
        # for the links to the Ernährungstagebuch's products (decision 0042).
        for table in ("ingredient_products", "tracker_products"):
            if not run(c, f"SELECT 1 FROM {table} WHERE key=?", target_key):
                linked = run(c, f"SELECT product_id FROM {table} WHERE key IN ({','.join('?' * len(keys))}) "
                                "ORDER BY rowid LIMIT 1", *keys)
                if linked:
                    run(c, f"INSERT INTO {table}(key,name,product_id) VALUES(?,?,?)", target_key, b.target, linked[0]["product_id"])
        merge_left_off(c, keys - {target_key}, target_key, b.target)
        rebuild_list(c)
    return {"recipes": changed}


def merge_left_off(c, keys, target_key, target):
    """After a merge, what was left off or marked under a merged name applies to the target (decision 0045):
    pantry staples, ingredients unticked for a recipe on the list, ingredients in the freezer for a plan entry."""
    if not keys:
        return
    marks = ",".join("?" * len(keys))
    if run(c, f"SELECT 1 FROM pantry WHERE key IN ({marks})", *keys):
        run(c, f"DELETE FROM pantry WHERE key IN ({marks})", *keys)
        run(c, "INSERT INTO pantry(key,name) VALUES(?,?) ON CONFLICT(key) DO NOTHING", target_key, target)

    def renamed(names, key_of, to):
        out = [to if key_of(n) in keys else n for n in names]
        return list(dict.fromkeys(out)) if out != names else None  # None: nothing to change

    for r in run(c, "SELECT id, excluded FROM shopping_recipes WHERE excluded IS NOT NULL"):
        if (new := renamed(json.loads(r["excluded"]), lambda k: k, target_key)) is not None:
            run(c, "UPDATE shopping_recipes SET excluded=? WHERE id=?", json.dumps(new, ensure_ascii=False), r["id"])
    for r in run(c, "SELECT id, thaw FROM plan WHERE thaw IS NOT NULL"):
        names = json.loads(r["thaw"])
        new = renamed(names, str.casefold, target)
        if new is not None:  # the target may already be there in another spelling
            new = [n for i, n in enumerate(new) if n.casefold() not in {m.casefold() for m in new[:i]}]
            run(c, "UPDATE plan SET thaw=? WHERE id=?", json.dumps(new, ensure_ascii=False), r["id"])


# --- Plan --------------------------------------------------------------------

@app.get("/api/plan")
def get_plan(start: date, days: Annotated[int, Query(ge=1, le=62)] = 7):
    """Plan entries in range (see plan_rows); thaw: names of ingredients in the freezer (decision 0036)."""
    rows = plan_rows(start, days)
    for r in rows:
        r["thaw"] = json.loads(r["thaw"] or "[]")
    return rows


def plan_rows(start, days):
    """Plan entries in range; list_id is the shopping_recipes id if the entry is on the list.
    leftover_of/leftover_day: the entry eats the leftovers of that (cook day) entry.
    recipe_id NULL: an entry without recipe, title is its own text (decision 0035)."""
    end = start + timedelta(days=days)
    return q(
        "SELECT p.id,p.day,p.servings,p.recipe_id,p.meal,p.leftover_of,lp.day leftover_day,"
        "coalesce(r.title,p.title) title,r.thumbnail,s.id list_id,p.thaw "
        "FROM plan p LEFT JOIN recipes r ON r.id=p.recipe_id LEFT JOIN shopping_recipes s ON s.plan_id=p.id "
        "LEFT JOIN plan lp ON lp.id=p.leftover_of "
        "WHERE p.day>=? AND p.day<? AND (p.recipe_id IS NULL OR r.id IS NOT NULL) "
        "ORDER BY p.day, " + MEAL_ORDER + ", p.id",
        start.isoformat(), end.isoformat(),
    )


# Within a day: Frühstück, Mittag, Abend, then entries without a slot.
MEAL_ORDER = "CASE p.meal " + " ".join(f"WHEN '{m}' THEN {n}" for n, m in enumerate(MEALS)) + f" ELSE {len(MEALS)} END"


def insert_plan(c, day, recipe_id, servings, leftover_of=None, meal=None, title=None):
    return run(c, "INSERT INTO plan(day,recipe_id,servings,leftover_of,meal,title) VALUES(?,?,?,?,?,?)",
               day.isoformat() if isinstance(day, date) else day, recipe_id, servings, leftover_of, meal, title)


@app.post("/api/plan")
def add_plan(b: PlanIn):
    """Plan a recipe on one or several days. With meal_prep, the first day is the cook day with
    the servings of all days; the others are leftover entries (not shopped for)."""
    days = sorted(set(b.days or ([b.day] if b.day else [])))
    if not days:
        raise HTTPException(400, "Mindestens einen Tag auswählen")
    if (b.recipe_id is None) == (b.title is None):
        raise HTTPException(400, "Rezept oder Text nötig")
    if b.title is not None:  # a reminder without recipe: no servings, nothing to shop or to prep
        with tx() as c:
            ids = [insert_plan(c, d, None, None, meal=b.meal, title=b.title) for d in days]
        return {"id": ids[0], "ids": ids}
    with tx() as c:
        rec = run(c, "SELECT servings FROM recipes WHERE id=?", b.recipe_id)
        if not rec:
            raise HTTPException(404, "Rezept nicht gefunden")
        per_day = b.servings or rec[0]["servings"] or 1
        if b.leftover_of is not None:
            if len(days) > 1 or not run(c, "SELECT id FROM plan WHERE id=? AND leftover_of IS NULL", b.leftover_of):
                raise HTTPException(400, "Kochtag für die Reste nicht gefunden")
            return {"id": (pid := insert_plan(c, days[0], b.recipe_id, per_day, b.leftover_of, b.meal)), "ids": [pid]}
        if b.meal_prep and len(days) > 1:
            cook = insert_plan(c, days[0], b.recipe_id, per_day * len(days), meal=b.meal)
            ids = [cook] + [insert_plan(c, d, b.recipe_id, per_day, cook, b.meal) for d in days[1:]]
        else:
            ids = [insert_plan(c, d, b.recipe_id, per_day, meal=b.meal) for d in days]
    return {"id": ids[0], "ids": ids}


@app.get("/api/plan/suggestions")
def plan_suggestions(start: date, days: Annotated[int, Query(ge=1, le=31)] = 7,
                     limit: Annotated[int, Query(ge=1, le=30)] = 6, offset: Annotated[int, Query(ge=0)] = 0,
                     tag: str | None = None):
    """"Was kochen wir?": well rated recipes not cooked for a while (decision 0028). Recipes planned in
    the range or cooked in the last RECENT_DAYS are left out; unrated counts as 3 stars. offset pages
    through the ranking ("Andere Vorschläge"), tag keeps recipes with that tag (decision 0030)."""
    today = date.today()
    rows = q(
        "SELECT r.id,r.title,r.thumbnail,r.rating,r.collection,r.servings,r.tags,"
        "(SELECT MAX(p.day) FROM plan p WHERE p.recipe_id=r.id AND p.day<=?) last_cooked,"
        "EXISTS(SELECT 1 FROM plan p WHERE p.recipe_id=r.id AND p.day>=? AND p.day<?) planned FROM recipes r",
        today.isoformat(), start.isoformat(), (start + timedelta(days=days)).isoformat())

    def score(r):
        since = (today - date.fromisoformat(r["last_cooked"])).days if r["last_cooked"] else NEVER_COOKED_DAYS
        return (r["rating"] or 3) * 10 + min(since, 90) / 3

    fresh = [r for r in rows if not r["planned"] and not (
        r["last_cooked"] and (today - date.fromisoformat(r["last_cooked"])).days < RECENT_DAYS)]
    if tag:
        fresh = [r for r in fresh if tag.casefold() in (t.casefold() for t in json.loads(r["tags"] or "[]"))]
    fresh.sort(key=lambda r: (-score(r), -r["id"]))
    return [{k: v for k, v in r.items() if k not in ("planned", "tags")} for r in fresh[offset:offset + limit]]


RECENT_DAYS = 14
NEVER_COOKED_DAYS = 60  # a never cooked recipe ranks like one cooked two months ago


@app.post("/api/plan/copy")
def copy_plan(b: PlanCopyIn):
    """Copy the plan of [source, source+days) to target; meal prep links are kept within the range."""
    shift = b.target - b.source
    if not shift:
        raise HTTPException(400, "Quell- und Zielwoche sind gleich")
    with tx() as c:
        rows = run(c, "SELECT id,day,recipe_id,servings,leftover_of,meal,title FROM plan WHERE day>=? AND day<? ORDER BY day,id",
                   b.source.isoformat(), (b.source + timedelta(days=b.days)).isoformat())
        new_ids = {}
        for r in rows:  # cook days come before their leftovers
            new_ids[r["id"]] = insert_plan(c, date.fromisoformat(r["day"]) + shift, r["recipe_id"], r["servings"],
                                           new_ids.get(r["leftover_of"]), r["meal"], r["title"])
    return {"added": len(rows), "ids": list(new_ids.values())}  # ids: for undo


@app.put("/api/plan/{pid}")
def update_plan(pid: int, b: PlanMoveIn):
    """Move an entry to another day and/or change its servings (the list keeps its own servings),
    or the text of an entry without recipe."""
    with tx() as c:
        if not (row := run(c, "SELECT recipe_id,thaw FROM plan WHERE id=?", pid)):
            raise HTTPException(404, "Planeintrag nicht gefunden")
        if b.thaw is not None and row[0]["recipe_id"] is not None:
            set_thaw(c, pid, unique_names(b.thaw), json.loads(row[0]["thaw"] or "[]"))
        if b.title and row[0]["recipe_id"] is None:
            run(c, "UPDATE plan SET title=? WHERE id=?", b.title, pid)
        if b.day:
            run(c, "UPDATE plan SET day=? WHERE id=?", b.day.isoformat(), pid)
        if b.servings and row[0]["recipe_id"] is not None:
            run(c, "UPDATE plan SET servings=? WHERE id=?", b.servings, pid)
        if b.meal is not None:
            run(c, "UPDATE plan SET meal=? WHERE id=?", b.meal or None, pid)
    return {"ok": True}


def set_thaw(c, pid, names, old):
    """Store the freezer ingredients of a plan entry. On the shopping list they are left off (they are at
    home); unmarked ones come back unless they are pantry staples."""
    run(c, "UPDATE plan SET thaw=? WHERE id=?", json.dumps(names, ensure_ascii=False) if names else None, pid)
    listed = run(c, "SELECT id,recipe_id,excluded FROM shopping_recipes WHERE plan_id=?", pid)
    if not listed:
        return
    keys, staples = {n.casefold() for n in names}, pantry_names(c)
    unmarked = {n.casefold() for n in old} - keys - set(staples)
    excluded = [k for k in json.loads(listed[0]["excluded"] or "[]") if k not in unmarked] + sorted(keys)
    run(c, "UPDATE shopping_recipes SET excluded=? WHERE id=?", excluded_json(c, None, excluded), listed[0]["id"])
    rebuild_list(c)


@app.delete("/api/plan/{pid}")
def del_plan(pid: int):
    """Delete an entry; leftover entries of a deleted cook day become ordinary meals."""
    with tx() as c:
        run(c, "DELETE FROM shopping_recipes WHERE plan_id=?", pid)
        run(c, "DELETE FROM plan WHERE id=?", pid)
        run(c, "UPDATE plan SET leftover_of=NULL WHERE leftover_of=?", pid)
        rebuild_list(c)
    return {"ok": True}


# --- Shopping list -----------------------------------------------------------
# The list is driven by shopping_recipes; see .docs/decisions/0007-per-recipe-shopping-list.md.

TO_BASE = {"kg": ("g", 1000), "l": ("ml", 1000)}
CAT_ORDER = {c: n for n, c in enumerate(importer.CATEGORIES)}


def aggregate(entries):
    """Sum ingredients over entries {ps: wanted servings, rs: recipe servings, ingredients, excluded};
    kg/l become g/ml. Keyed by (lowercased name, unit). Notes ("light", "Bio") are collected
    without duplicates, so variants moved to the note stay visible on the list. to_taste: an amount
    plus at least one "n.B." in the same unit, so the hint isn't swallowed by the sum."""
    agg = {}
    for p in entries:
        f = (p["ps"] or p["rs"] or 1) / (p["rs"] or 1)
        excluded = set(json.loads(p.get("excluded") or "[]"))
        for i in json.loads(p["ingredients"]):
            if i["name"].strip().casefold() in excluded:  # unticked in the check dialog / pantry
                continue
            amt, unit = i.get("amount"), i.get("unit")
            if amt is not None and unit in TO_BASE:
                unit, m = TO_BASE[unit]
                amt *= m
            e = agg.setdefault(
                (i["name"].strip().lower(), unit),
                {"name": i["name"].strip(), "amount": None, "unit": unit,
                 "category": i.get("category") or "Sonstiges", "note": None, "to_taste": False},
            )
            if amt is not None:
                e["amount"] = round((e["amount"] or 0) + amt * f, 1)
            else:
                e["to_taste"] = True
            note = (i.get("note") or "").strip()
            if note and note.lower() not in [n.lower() for n in (e["note"] or "").split(", ") if n]:
                e["note"] = f'{e["note"]}, {note}' if e["note"] else note
    for e in agg.values():
        e["to_taste"] = e["to_taste"] and e["amount"] is not None  # only "n.B." anyway: nothing to add
    return agg


def needs_more(old_amount, new_amount):
    """True if the list now asks for more than when the item was checked."""
    if new_amount is None:
        return False
    return old_amount is None or new_amount > old_amount + 1e-9


def rebuild_list(c):
    """Recompute derived items from shopping_recipes. Manual items are untouched.

    Checked/cleared state carries over per (name, unit), unless the required amount
    grew (a newly added recipe needs more than what was already bought).
    """
    entries = run(
        c,
        "SELECT s.servings ps, r.servings rs, r.ingredients, s.excluded FROM shopping_recipes s "
        "JOIN recipes r ON r.id=s.recipe_id",
    )
    agg = aggregate(entries)
    old = {(r["name"].lower(), r["unit"]): r
           for r in run(c, "SELECT name,unit,amount,checked,cleared FROM shopping WHERE manual=0")}
    run(c, "DELETE FROM shopping WHERE manual=0")
    for k, e in agg.items():
        o = old.get(k)
        keep = o is not None and not needs_more(o["amount"], e["amount"])
        run(c, "INSERT INTO shopping(name,amount,unit,category,note,to_taste,checked,cleared) VALUES(?,?,?,?,?,?,?,?)",
            e["name"], e["amount"], e["unit"], e["category"], e["note"], int(e["to_taste"]),
            o["checked"] if keep else 0, o["cleared"] if keep else 0)


@app.get("/api/shopping")
def shopping():
    """Recipes on the list plus visible items (categories in store-walk order, not alphabetical).
    pantry: pantry staples the list recipes need but that were left off, as a reminder to check them.
    frequent: items often added by hand that aren't on the list (decision 0030)."""
    with tx() as c:
        recipes_on_list = run(
            c,
            "SELECT s.id,s.plan_id,s.recipe_id,s.servings,s.excluded,r.title,r.thumbnail,p.day FROM shopping_recipes s "
            "JOIN recipes r ON r.id=s.recipe_id LEFT JOIN plan p ON p.id=s.plan_id "
            "ORDER BY p.day IS NULL, p.day, s.id",
        )
        items = run(c, "SELECT id,name,amount,unit,category,note,to_taste,checked,manual FROM shopping WHERE cleared=0")
        staples = pantry_names(c)
        history = run(c, "SELECT key,name FROM manual_history WHERE count>=? ORDER BY count DESC, name", FREQUENT_MIN)
    on_list = {i["name"].strip().casefold() for i in items}
    frequent = [h["name"] for h in history if h["key"] not in on_list][:FREQUENT_LIMIT]
    items.sort(key=lambda i: (i["checked"], CAT_ORDER.get(i["category"], len(CAT_ORDER)), i["name"].lower()))
    reminder = {}
    for r in recipes_on_list:
        r["excluded"] = json.loads(r["excluded"] or "[]")
        reminder.update((k, staples[k]) for k in r["excluded"] if k in staples)
    return {"recipes": recipes_on_list, "items": items,
            "pantry": sorted(reminder.values(), key=str.casefold), "frequent": frequent}


def pantry_names(c):
    """Pantry staples: casefolded name -> name."""
    return {r["key"]: r["name"] for r in run(c, "SELECT key,name FROM pantry")}


def excluded_json(c, recipe_id, names, thaw=None):
    """Stored form of the left-off ingredients: given names, or (None) the recipe's pantry staples plus the
    ingredients in the freezer for this plan entry (thaw: JSON list of names, decision 0036)."""
    if names is None:
        staples = pantry_names(c)
        ings = json.loads(run(c, "SELECT ingredients FROM recipes WHERE id=?", recipe_id)[0]["ingredients"])
        keys = [i["name"].strip().casefold() for i in ings if i["name"].strip().casefold() in staples]
        keys += [n.casefold() for n in json.loads(thaw or "[]")]
    else:
        keys = [n.casefold() for n in names]
    keys = list(dict.fromkeys(keys))
    return json.dumps(keys, ensure_ascii=False) if keys else None


@app.post("/api/shopping/recipes")
def add_list_recipe(b: ListRecipeIn):
    with tx(immediate=True) as c:  # the same plan entry twice at once (double tap): one list recipe
        if b.plan_id is not None:
            p = run(c, "SELECT id,recipe_id,servings,leftover_of,thaw FROM plan WHERE id=?", b.plan_id)
            if not p:
                raise HTTPException(404, "Planeintrag nicht gefunden")
            if p[0]["leftover_of"]:
                raise HTTPException(400, "Reste werden nicht eingekauft: das Rezept steht am Kochtag auf der Liste")
            if p[0]["recipe_id"] is None:
                raise HTTPException(400, "Ein Eintrag ohne Rezept hat nichts zum Einkaufen")
            existing = run(c, "SELECT id FROM shopping_recipes WHERE plan_id=?", b.plan_id)
            if existing:
                return {"id": existing[0]["id"]}
            lid = run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(?,?,?,?)",
                      p[0]["id"], p[0]["recipe_id"], b.servings or p[0]["servings"],
                      excluded_json(c, p[0]["recipe_id"], b.excluded, p[0]["thaw"]))
        elif b.recipe_id is not None:
            r = run(c, "SELECT servings FROM recipes WHERE id=?", b.recipe_id)
            if not r:
                raise HTTPException(404, "Rezept nicht gefunden")
            lid = run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(NULL,?,?,?)",
                      b.recipe_id, b.servings or r[0]["servings"] or 1, excluded_json(c, b.recipe_id, b.excluded))
        else:
            raise HTTPException(400, "Planeintrag oder Rezept nötig")
        rebuild_list(c)
    return {"id": lid}


@app.post("/api/shopping/recipes/range")
def add_list_range(b: RangeIn):
    """Put all plan entries in [start, end) on the list that aren't on it yet, without their
    pantry staples. Leftover entries are skipped: their cook day buys for them."""
    with tx() as c:
        entries = run(c, "SELECT p.id,p.recipe_id,p.servings,p.thaw FROM plan p WHERE p.day>=? AND p.day<? "
                         "AND p.recipe_id IS NOT NULL AND p.leftover_of IS NULL AND NOT EXISTS (SELECT 1 FROM shopping_recipes s WHERE s.plan_id=p.id)",
                      b.start.isoformat(), b.end.isoformat())
        ids = [run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(?,?,?,?)",
                   p["id"], p["recipe_id"], p["servings"], excluded_json(c, p["recipe_id"], None, p["thaw"]))
               for p in entries]
        rebuild_list(c)
    return {"added": len(entries), "ids": ids}


@app.put("/api/shopping/recipes/{lid}")
def set_list_servings(lid: int, b: ListServingsIn):
    """Servings to buy and/or left-off ingredients for one recipe on the list; the plan entry
    keeps its own servings."""
    with tx() as c:
        row = run(c, "SELECT id,recipe_id FROM shopping_recipes WHERE id=?", lid)
        if not row:
            raise HTTPException(404, "Rezept ist nicht auf der Einkaufsliste")
        if b.servings:
            run(c, "UPDATE shopping_recipes SET servings=? WHERE id=?", b.servings, lid)
        if b.excluded is not None:
            run(c, "UPDATE shopping_recipes SET excluded=? WHERE id=?", excluded_json(c, row[0]["recipe_id"], b.excluded), lid)
        rebuild_list(c)
    return {"ok": True}


# --- Pantry (decision 0027) ----------------------------------------------------

@app.get("/api/pantry")
def pantry():
    """Pantry staples: unticked by default when a recipe goes on the list."""
    with tx() as c:
        return sorted(pantry_names(c).values(), key=str.casefold)


@app.put("/api/pantry")
def set_pantry(b: PantryIn):
    with tx() as c:
        if b.have:
            run(c, "INSERT OR REPLACE INTO pantry(key,name) VALUES(?,?)", b.name.casefold(), b.name)
        else:
            run(c, "DELETE FROM pantry WHERE key=?", b.name.casefold())
    return pantry()


LIST_RECIPE_COLUMNS = "plan_id,recipe_id,servings,excluded"
ITEM_COLUMNS = "name,amount,unit,category,note,to_taste,checked,manual,cleared"


def removed_recipes(rows):
    """shopping_recipes rows as POST /api/shopping/restore takes them back."""
    return [{**r, "excluded": json.loads(r["excluded"] or "[]")} for r in rows]


@app.delete("/api/shopping/recipes/{lid}")
def del_list_recipe(lid: int):
    """Answers the removed recipe and the state of the derived items, for undo (restore)."""
    with tx() as c:
        gone = run(c, f"SELECT {LIST_RECIPE_COLUMNS} FROM shopping_recipes WHERE id=?", lid)
        items = run(c, f"SELECT {ITEM_COLUMNS} FROM shopping WHERE manual=0 AND (checked=1 OR cleared=1)")
        run(c, "DELETE FROM shopping_recipes WHERE id=?", lid)
        rebuild_list(c)
    return {"ok": True, "recipes": removed_recipes(gone), "items": items}


@app.post("/api/shopping/restore")
def restore_list(b: RestoreIn):
    """Undo of a removal (decision 0048): recipes not on the list again (and whose plan entry and recipe
    still exist) come back, manual items not on the list come back, derived items get their state back."""
    with tx(immediate=True) as c:
        added = 0
        for r in b.recipes:
            if not run(c, "SELECT 1 FROM recipes WHERE id=?", r.recipe_id):
                continue
            if r.plan_id is not None and (not run(c, "SELECT 1 FROM plan WHERE id=?", r.plan_id)
                                          or run(c, "SELECT 1 FROM shopping_recipes WHERE plan_id=?", r.plan_id)):
                continue
            run(c, "INSERT INTO shopping_recipes(plan_id,recipe_id,servings,excluded) VALUES(?,?,?,?)",
                r.plan_id, r.recipe_id, r.servings, excluded_json(c, r.recipe_id, r.excluded))
            added += 1
        if added:
            rebuild_list(c)
        for i in b.items:
            if i.manual:
                if not run(c, "SELECT 1 FROM shopping WHERE manual=1 AND name=? COLLATE NOCASE AND unit IS ?", i.name, i.unit):
                    category = i.category if i.category in importer.CATEGORIES else "Sonstiges"
                    run(c, "INSERT INTO shopping(name,amount,unit,category,note,to_taste,checked,manual) VALUES(?,?,?,?,?,?,?,1)",
                        i.name, i.amount, i.unit, category, i.note, int(i.to_taste), int(i.checked))
            else:
                run(c, "UPDATE shopping SET checked=?, cleared=? WHERE manual=0 AND name=? COLLATE NOCASE AND unit IS ?",
                    int(i.checked), int(i.cleared), i.name, i.unit)
    return {"ok": True}


@app.post("/api/shopping")
def add_item(b: ItemIn):
    name = b.name.strip()
    if not name:
        raise HTTPException(400, "Name fehlt")
    with tx() as c:
        remember_manual(c, name)
        return {"id": run(c, "INSERT INTO shopping(name,category,manual) VALUES(?,?,1)", name, "Sonstiges")}


def remember_manual(c, name):
    """Count an item added by hand, for the "Häufig" suggestions."""
    run(c, "INSERT INTO manual_history(key,name,count) VALUES(?,?,1) "
           "ON CONFLICT(key) DO UPDATE SET count=count+1, name=excluded.name", name.casefold(), name)


FREQUENT_MIN = 2  # added at least this often to count as a regular item
FREQUENT_LIMIT = 8


@app.delete("/api/shopping/checked")
def clear_checked():
    """Manual checked items are deleted; derived ones are hidden (see rebuild_list). The app keeps what it
    removed for undo (restore), also offline."""
    with tx() as c:
        run(c, "DELETE FROM shopping WHERE checked=1 AND manual=1")
        run(c, "UPDATE shopping SET cleared=1 WHERE checked=1 AND manual=0")
    return {"ok": True}


@app.delete("/api/shopping")
def clear_list():
    """Empty the whole list: recipes and all items. Answers what was removed, for undo (restore)."""
    with tx() as c:
        recipes = run(c, f"SELECT {LIST_RECIPE_COLUMNS} FROM shopping_recipes ORDER BY id")
        items = run(c, f"SELECT {ITEM_COLUMNS} FROM shopping")
        run(c, "DELETE FROM shopping_recipes")
        run(c, "DELETE FROM shopping")
    return {"ok": True, "recipes": removed_recipes(recipes), "items": items}


@app.post("/api/shopping/check")
def check_by_key(b: CheckByKeyIn):
    """Used by the frontend's offline queue (decision 0010). Case-insensitive name match,
    exact unit match; updating nothing is not an error (item may be gone meanwhile)."""
    key = b.name.casefold()
    with tx() as c:
        rows = run(c, "SELECT id,name FROM shopping WHERE unit IS ?", b.unit or None)
        ids = [r["id"] for r in rows if r["name"].strip().casefold() == key]
        c.executemany("UPDATE shopping SET checked=? WHERE id=?", [(int(b.checked), i) for i in ids])
    return {"updated": len(ids)}


@app.patch("/api/shopping/{iid}")
def check(iid: int, b: CheckIn):
    q("UPDATE shopping SET checked=? WHERE id=?", int(b.checked), iid)
    return {"ok": True}


# --- Backup: all recipes as one JSON file (decision 0029) ---------------------------------------------------

BACKUP_FORMAT = "essensplaner"


class BackupRecipe(RecipeIn):
    rating: int | None = Field(None, ge=1, le=5)
    notes: Annotated[str, StringConstraints(max_length=2000)] | None = None
    photo: str | None = None  # base64 JPEG of an own or downloaded picture


class BackupProduct(ProductIn):
    links: list[IngredientName] = Field(default_factory=list, max_length=500)  # linked ingredient names


class BackupIn(BaseModel):
    format: Literal[BACKUP_FORMAT]
    recipes: list[BackupRecipe] = Field(max_length=10000)
    collections: list[Text] = Field(default_factory=list, max_length=1000)
    pantry: list[IngredientName] = Field(default_factory=list, max_length=10000)
    products: list[BackupProduct] = Field(default_factory=list, max_length=10000)


@app.get("/api/backup")
def export_backup():
    """Download of all recipes (with ratings, tags and pictures), collections and pantry staples."""
    recipes_out = []
    for r in q("SELECT * FROM recipes ORDER BY id"):
        parse_recipe(r)
        photo = None
        path = f"{THUMBS}/{r['id']}.jpg"
        if (r["thumbnail"] or "").startswith("thumbs/") and os.path.isfile(path):
            with open(path, "rb") as f:
                photo = base64.b64encode(f.read()).decode()
        recipes_out.append({k: r[k] for k in ("title", "servings", "collection", "source_url", "ingredients",
                                               "steps", "tags", "rating", "notes", "facts")} | {"photo": photo})
    products_out = []
    for p in local_products():
        path = f"{THUMBS}/p{p['id']}.jpg"
        photo = None
        if p["image"] and os.path.isfile(path):
            with open(path, "rb") as f:
                photo = base64.b64encode(f.read()).decode()
        products_out.append({k: p[k] for k in (*PRODUCT_COLUMNS, "portions", "source")} | {"links": p["ingredients"], "photo": photo})
    data = {"format": BACKUP_FORMAT, "version": 1, "exported": date.today().isoformat(),
            "collections": [c["name"] for c in q("SELECT name FROM collections ORDER BY id")],
            "pantry": pantry(), "recipes": recipes_out, "products": products_out}
    return Response(json.dumps(data, ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="essensplaner-{date.today().isoformat()}.json"'})


@app.post("/api/backup")
def import_backup(b: BackupIn):
    """Add the recipes of a backup file. A recipe already saved (same title and link) is skipped,
    so importing the same file twice changes nothing."""
    added = skipped = 0
    with tx() as c:
        existing = {(r["title"].strip().casefold(), importer.normalize_url(r["source_url"]))
                    for r in run(c, "SELECT title,source_url FROM recipes")}
        for name in b.collections:
            if name:
                ensure_collection(c, name)
        for name in b.pantry:
            run(c, "INSERT OR IGNORE INTO pantry(key,name) VALUES(?,?)", name.casefold(), name)
        photos = []
        for r in b.recipes:
            key = (r.title.casefold(), importer.normalize_url(r.source_url))
            if key in existing:
                skipped += 1
                continue
            existing.add(key)
            rid = run(c, "INSERT INTO recipes(title,servings,collection,source_url,ingredients,steps,tags,rating,notes,facts) "
                         "VALUES(?,?,?,?,?,?,?,?,?,?)", *recipe_values(r, ensure_collection(c, r.collection)),
                      json.dumps(r.tags or [], ensure_ascii=False), r.rating, r.notes or None, facts_json(r.facts))
            if r.photo:
                photos.append((rid, r.photo))
            added += 1
        for rid, photo in photos:
            try:
                data = base64.b64decode(photo, validate=True)
            except ValueError:
                continue
            if data.startswith(b"\xff\xd8\xff") and len(data) <= PHOTO_MAX_BYTES:
                with open(f"{THUMBS}/{rid}.jpg", "wb") as f:
                    f.write(data)
                run(c, "UPDATE recipes SET thumbnail=? WHERE id=?", f"thumbs/{rid}.jpg?v={time.time_ns() // 1_000_000}", rid)
        for p in b.products:  # same EAN, or same name and brand without EAN: already there, only the links are added
            same = (run(c, "SELECT id FROM products WHERE ean=?", p.ean) if p.ean else
                    run(c, "SELECT id FROM products WHERE ean IS NULL AND name=? COLLATE NOCASE AND "
                           "coalesce(brand,'')=? COLLATE NOCASE", p.name, p.brand or ""))
            if same:
                pid = same[0]["id"]
            else:
                pid = run(c, f"INSERT INTO products({','.join(PRODUCT_COLUMNS)},portions,source,created) "
                             f"VALUES({','.join('?' * (len(PRODUCT_COLUMNS) + 3))})", *product_values(p),
                          json.dumps([x.model_dump() for x in p.portions], ensure_ascii=False), p.source,
                          date.today().isoformat())
                try:
                    store_product_image(c, pid, jpeg_of(p.model_copy(update={"image_url": None})) if p.photo else None)
                except HTTPException:
                    pass  # broken picture in the file: product without picture
            for name in p.links:
                run(c, "INSERT OR IGNORE INTO ingredient_products(key,name,product_id) VALUES(?,?,?)", name.casefold(), name, pid)
    return {"added": added, "skipped": skipped}


app.mount("/thumbs", StaticFiles(directory=THUMBS), name="thumbs")
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
