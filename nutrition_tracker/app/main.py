"""Ernährungstagebuch: FastAPI app with SQLite (decisions 0037, 0038).

Persons are the HA users that open the tracker (ingress user headers). Diary, goals, favourites
and the recently searched products are private per person; products are shared.
"""
import asyncio
import base64
import json
import logging
import mimetypes
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlparse

import requests
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints, field_validator
from starlette.concurrency import run_in_threadpool

# Add-on options must be in the environment before llm is imported (it reads ANTHROPIC_MODEL).
try:
    OPTS = json.load(open("/data/options.json"))
except Exception:
    OPTS = {}
if OPTS.get("anthropic_api_key"):
    os.environ["ANTHROPIC_API_KEY"] = OPTS["anthropic_api_key"]
if OPTS.get("model"):
    os.environ["ANTHROPIC_MODEL"] = OPTS["model"]
from app import ha_sensors, link, llm, products  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
mimetypes.add_type("text/javascript", ".js")  # some platforms (Windows registry) map .js to text/plain
mimetypes.add_type("text/css", ".css")

# NUTRITION_TRACKER_DATA overrides the data folder (tests, local dev); in HA it is /data.
BASE = os.environ.get("NUTRITION_TRACKER_DATA") or ("/data" if os.path.isdir("/data") else ".")
DB = f"{BASE}/nutrition_tracker.db"
THUMBS = f"{BASE}/thumbs"
STATIC = os.path.join(os.path.dirname(__file__), "static")
PHOTO_MAX_BYTES = 5 * 1024 * 1024
os.makedirs(THUMBS, exist_ok=True)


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


SLOTS = ("morning", "noon", "evening")  # Morgens, Mittags, Abends
DEFAULT_SLOT_START = {"noon": "11:00", "evening": "15:00"}  # FDDB's boundaries; Morgens starts at 00:00

SCHEMA = (
    # HA users who opened the tracker; id = HA user id (ingress header), name = display name.
    "CREATE TABLE IF NOT EXISTS persons(id TEXT PRIMARY KEY, name TEXT NOT NULL, first_seen TEXT, last_seen TEXT)",
    # Per person: body data, day goals (the week goal is 7x) and where the meal slots start.
    "CREATE TABLE IF NOT EXISTS profiles(person_id TEXT PRIMARY KEY, height_cm REAL, start_weight REAL, target_weight REAL, "
    "kcal REAL, protein REAL, carbs REAL, fat REAL, noon_from TEXT, evening_from TEXT)",
    # Shared products: values per 100 g, image = thumbs/p<id>.jpg, portions = JSON [{name, grams}].
    # source: openfoodfacts, photo, manual, estimate (generic food, values estimated by the model).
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
)


def ensure_column(c, table, column, ddl):
    if column not in {r[1] for r in c.execute(f"PRAGMA table_info({table})")}:
        c.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")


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
)


def one_entry_per_plan(c):
    now = datetime.now().isoformat(timespec="seconds")
    doubles = c.execute("SELECT person_id, plan_id, min(rowid) AS keep FROM entries WHERE deleted=0 AND plan_id IS NOT NULL "
                        "GROUP BY person_id, plan_id HAVING count(*) > 1").fetchall()
    for d in doubles:
        c.execute("UPDATE entries SET deleted=1, updated=? WHERE person_id=? AND plan_id=? AND deleted=0 AND rowid<>?",
                  (now, *d))  # person_id, plan_id, keep
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS entries_plan ON entries(person_id, plan_id) WHERE deleted=0 AND plan_id IS NOT NULL")


def migrate():
    c = sqlite3.connect(DB, timeout=15, isolation_level=None)
    try:
        version = c.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError(f"database schema v{version} is newer than this add-on (v{len(MIGRATIONS)})")
        if version < len(MIGRATIONS) and c.execute("SELECT EXISTS(SELECT 1 FROM entries)").fetchone()[0]:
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
            logging.getLogger("nutrition_tracker.db").info("migration %d applied: %s", number, name)
    finally:
        c.close()


def init_db():
    seen.clear()
    with tx() as c:
        for stmt in SCHEMA:
            run(c, stmt)
    migrate()
    with tx() as c:
        for p in run(c, "SELECT id, image FROM products WHERE image LIKE 'thumbs/%'"):
            if not os.path.isfile(os.path.join(THUMBS, p["image"].split("?")[0].removeprefix("thumbs/"))):
                run(c, "UPDATE products SET image=NULL WHERE id=?", p["id"])


seen = {}  # person id -> name as last stored, so a request doesn't write the person every time
init_db()

# The Essensplaner, if installed in the same Home Assistant (decision 0042).
PLANNER = link.Partner("nutrition_tracker", "meal_planner", 8099, "MEAL_PLANNER_URL")
SENSORS = None  # inside HA: the persons' sensors (decision 0043)


@asynccontextmanager
async def lifespan(_app):
    """Inside HA (Supervisor token present): publish the sensors of the persons who switched them on."""
    global SENSORS
    task = None
    if token := os.environ.get("SUPERVISOR_TOKEN"):
        SENSORS = ha_sensors.PersonSensors(ha_sensors.HaApi(token), sensor_persons, sensor_day)
        task = asyncio.create_task(SENSORS.run())
    yield
    SENSORS = None
    if task:
        task.cancel()


app = FastAPI(lifespan=lifespan)


@app.middleware("http")
async def only_ingress(request: Request, call_next):
    """Inside HA only through ingress; api/link/... is for the Essensplaner's calls over the internal
    network, not for the browser (decisions 0042, 0044)."""
    path, caller = request.url.path, request.client.host if request.client else ""
    if not await run_in_threadpool(PLANNER.admits, path, caller):
        detail = "Nur der Essensplaner darf das." if path.startswith("/api/link/") else "Nur über Home Assistant erreichbar."
        return JSONResponse(status_code=403, content={"detail": detail})
    return await call_next(request)


@app.middleware("http")
async def revalidate_static(request: Request, call_next):
    """Frontend files and pictures: always revalidate, so phones never mix modules of two versions."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    elif request.method != "GET" and response.status_code < 400 and SENSORS:
        SENSORS.changed()  # an entry, measurement or goal may have changed: publish the sensors now
    return response


# German labels for validation errors; FastAPI's default messages are English.
FIELD_LABELS = {
    "name": "Name", "ean": "EAN", "brand": "Marke", "quantity": "Füllmenge", "package_grams": "Packungsgewicht",
    "piece_grams": "Gewicht pro Stück", "kcal": "kcal", "protein": "Eiweiß", "carbs": "Kohlenhydrate", "fat": "Fett",
    "saturated_fat": "Gesättigte Fettsäuren", "sugar": "Zucker", "fiber": "Ballaststoffe", "salt": "Salz",
    "portions": "Portionen", "grams": "Gramm", "source": "Quelle", "image_url": "Bild", "photo": "Foto",
    "images": "Bilder", "image": "Foto", "day": "Datum", "time": "Uhrzeit", "slot": "Mahlzeit", "product_id": "Produkt",
    "amount": "Menge", "unit": "Einheit", "portion": "Portion", "action": "Aktion", "ids": "Einträge",
    "new_ids": "Neue Einträge", "eid": "Eintrag", "height_cm": "Größe", "start_weight": "Startgewicht",
    "target_weight": "Zielgewicht", "goals": "Ziele", "noon_from": "Mittags ab", "evening_from": "Abends ab",
    "q": "Suche", "pid": "Produkt", "recipe_id": "Rezept", "rid": "Rezept", "servings": "Portionen",
    "total_grams": "Gesamtgewicht", "items": "Zutaten", "item": "Zutat", "all": "Alle", "persons": "Personen",
    "kind": "Art", "value": "Wert", "days": "Zeitraum", "from": "Von", "to": "Bis",
    "planner_recipe_id": "Rezept aus dem Essensplaner", "plan_id": "Planeintrag", "meal": "Mahlzeit",
    "thumbnail": "Bild", "products": "Produkte", "ref": "Produkt", "plans": "Planeinträge", "on": "Sensoren", "base": "Stand",
}


@app.exception_handler(RequestValidationError)
async def german_validation_error(request: Request, exc: RequestValidationError):
    def where(loc):
        parts = [p for p in loc if p not in ("body", "query", "path")]
        return " ".join(f"{p + 1}." if isinstance(p, int) else FIELD_LABELS.get(p, str(p)) for p in parts) or "Anfrage"

    fields = dict.fromkeys(where(e["loc"]) for e in exc.errors())
    return JSONResponse(status_code=422, content={"detail": "Ungültige Eingabe: " + ", ".join(fields)})


# --- Persons (decision 0038) ---------------------------------------------------------------------
# HA's ingress sends the logged-in user; the Supervisor sets these headers itself and drops ones the
# browser sends. Inside HA only ingress requests get here (only_ingress), so they can be trusted. Without them (local development, tests without headers) everything belongs to one
# local person.
LOCAL_PERSON = ("local", "Ich")


def person(request: Request):
    uid = (request.headers.get("x-remote-user-id") or "").strip()
    name = (request.headers.get("x-remote-user-display-name") or request.headers.get("x-remote-user-name") or "").strip()
    identified = bool(uid)
    if not uid:
        uid, name = LOCAL_PERSON
    name = name[:100] or "Unbekannt"
    if seen.get(uid) != name:
        now = datetime.now().isoformat(timespec="seconds")
        q("INSERT INTO persons(id,name,first_seen,last_seen) VALUES(?,?,?,?) "
          "ON CONFLICT(id) DO UPDATE SET name=excluded.name, last_seen=excluded.last_seen", uid, name, now, now)
        seen[uid] = name
    return {"id": uid, "name": name, "identified": identified}


Person = Annotated[dict, Depends(person)]

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ClockTime = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Unit = Literal["g", "ml", "portion", "piece", "package"]
EntryId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{8,64}$")]
Slot = Literal[SLOTS]


# --- Profile and goals --------------------------------------------------------------------------

class GoalsIn(BaseModel):
    """Per day; None = no goal."""
    kcal: float | None = Field(None, gt=0, le=20000)
    protein: float | None = Field(None, ge=0, le=2000)
    carbs: float | None = Field(None, ge=0, le=2000)
    fat: float | None = Field(None, ge=0, le=2000)


class ProfileIn(BaseModel):
    height_cm: float | None = Field(None, ge=50, le=260)
    start_weight: float | None = Field(None, ge=20, le=400)
    target_weight: float | None = Field(None, ge=20, le=400)
    goals: GoalsIn = Field(default_factory=GoalsIn)
    noon_from: ClockTime = DEFAULT_SLOT_START["noon"]
    evening_from: ClockTime = DEFAULT_SLOT_START["evening"]


def profile_of(pid):
    rows = q("SELECT * FROM profiles WHERE person_id=?", pid)
    p = rows[0] if rows else {}
    return {
        "height_cm": p.get("height_cm"), "start_weight": p.get("start_weight"), "target_weight": p.get("target_weight"),
        "goals": {k: p.get(k) for k in products.MACROS},
        "noon_from": p.get("noon_from") or DEFAULT_SLOT_START["noon"],
        "evening_from": p.get("evening_from") or DEFAULT_SLOT_START["evening"],
    }


def sensors_of(pid):
    """available: inside HA; key: switched on, with these entity ids."""
    row = q("SELECT key FROM ha_sensors WHERE person_id=?", pid)
    key = row[0]["key"] if row else None
    return {"available": SENSORS is not None, "on": bool(key), "entities": ha_sensors.entity_ids(key) if key else []}


@app.get("/api/health")
def health():
    """For the Supervisor's watchdog (config.yaml, decision 0046): the app answers and the database opens."""
    q("SELECT 1")
    return {"ok": True}


@app.get("/api/profile")
def get_profile(me: Person):
    return {"person": me, "llm": llm.available(), "planner": PLANNER.available(), "sensors": sensors_of(me["id"]),
            **profile_of(me["id"])}


@app.put("/api/profile")
def put_profile(b: ProfileIn, me: Person):
    if b.evening_from <= b.noon_from:
        raise HTTPException(400, "Abends muss später beginnen als Mittags.")
    q("INSERT OR REPLACE INTO profiles(person_id,height_cm,start_weight,target_weight,kcal,protein,carbs,fat,noon_from,evening_from) "
      "VALUES(?,?,?,?,?,?,?,?,?,?)", me["id"], b.height_cm, b.start_weight, b.target_weight,
      *(getattr(b.goals, k) for k in products.MACROS), b.noon_from, b.evening_from)
    return get_profile(me)


def slot_at(clock, profile):
    """The meal slot a time of day falls into."""
    return "evening" if clock >= profile["evening_from"] else "noon" if clock >= profile["noon_from"] else "morning"


# --- Products -----------------------------------------------------------------------------------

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
    source: Literal["openfoodfacts", "photo", "manual", "estimate"] = "manual"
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


def product_out(p, me=None):
    p = dict(p)
    p["portions"] = json.loads(p.get("portions") or "[]")
    if me:
        p["favorite"] = bool(q("SELECT 1 FROM favorites WHERE person_id=? AND product_id=?", me["id"], p["id"]))
    return p


def get_product(pid, me=None):
    rows = q("SELECT * FROM products WHERE id=?", pid)
    if not rows:
        raise HTTPException(404, "Produkt nicht gefunden")
    return product_out(rows[0], me)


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


def duplicate_ean(c, ean, pid=None):
    if ean and (dup := run(c, "SELECT id, name FROM products WHERE ean=? AND id IS NOT ?", ean, pid)):
        raise HTTPException(409, f"Dieses Produkt ist schon gespeichert: „{dup[0]['name']}“.")


def insert_product(b: ProductIn):
    data = jpeg_of(b)
    with tx() as c:
        duplicate_ean(c, b.ean)
        pid = run(c, f"INSERT INTO products({','.join(PRODUCT_COLUMNS)},portions,source,created) "
                     f"VALUES({','.join('?' * (len(PRODUCT_COLUMNS) + 3))})", *product_values(b),
                  json.dumps([p.model_dump() for p in b.portions], ensure_ascii=False), b.source, date.today().isoformat())
        store_product_image(c, pid, data)
    return pid


SEARCH_SHOWN = 30


@app.get("/api/products")
@app.get("/api/link/products")
def list_products(me: Person, text: Annotated[str, Query(alias="q", max_length=200)] = ""):
    """All products by name, or with ?q= the ones whose name or brand contains every word, those this
    person entered most often first. favorite: in this person's favourites."""
    words = [w.casefold() for w in text.split()]
    rows = q("SELECT p.*, (SELECT count(*) FROM entries e WHERE e.product_id=p.id AND e.person_id=? AND e.deleted=0) used, "
             "EXISTS(SELECT 1 FROM favorites f WHERE f.product_id=p.id AND f.person_id=?) favorite "
             "FROM products p ORDER BY p.name COLLATE NOCASE, p.brand COLLATE NOCASE", me["id"], me["id"])
    if words:  # in Python: SQLite's lower() and LIKE only fold ASCII, not Ä/Ö/Ü
        rows = [r for r in rows if all(w in f"{r['name']} {r['brand'] or ''}".casefold() for w in words)]
        rows = sorted(rows, key=lambda r: -r["used"])[:SEARCH_SHOWN]
    return [product_out(r) | {"favorite": bool(r["favorite"])} for r in rows]


@app.get("/api/products/lookup")
@app.get("/api/link/products/lookup")
def lookup_product(ean: str, me: Person):
    """A scanned EAN: the own product ({product}), else a draft from Open Food Facts ({draft}), else 404."""
    ean = "".join(ean.split())
    if not products.valid_ean(ean):
        raise HTTPException(400, "Ungültige EAN-Nummer. Bitte die Ziffern unter dem Strichcode prüfen.")
    if own := q("SELECT id FROM products WHERE ean=?", ean):
        return {"product": get_product(own[0]["id"], me)}
    try:
        draft = products.lookup_off(ean)
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    if not draft:
        raise HTTPException(404, "Produkt nicht gefunden")
    return {"draft": draft}


@app.get("/api/products/off")
def search_off(text: Annotated[str, Field(min_length=2, max_length=100)]):
    """Open Food Facts products by name (drafts, not saved). Open Food Facts allows only a few searches a
    minute, so the app searches there only on request."""
    try:
        return products.search_off(text.strip())
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e


class OffPickIn(BaseModel):
    ean: str

    @field_validator("ean")
    @classmethod
    def check_ean(cls, v):
        v = "".join(v.split())
        if not products.valid_ean(v):
            raise ValueError("invalid EAN")
        return v


@app.post("/api/products/off")
def save_off_product(b: OffPickIn, me: Person):
    """A product picked from the Open Food Facts search: the own one with this EAN, else saved from Open Food Facts."""
    if own := q("SELECT id FROM products WHERE ean=?", b.ean):
        return get_product(own[0]["id"], me)
    try:
        draft = products.lookup_off(b.ean)
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    if not draft or not draft["name"]:
        raise HTTPException(404, "Produkt nicht gefunden")
    draft.pop("thumb_url", None)
    return get_product(insert_product(ProductIn(**draft)), me)


class ProductPhotosIn(BaseModel):
    images: list[Annotated[str, StringConstraints(max_length=4_000_000)]] = Field(min_length=1, max_length=2)


@app.post("/api/products/read")
def read_product_photos(b: ProductPhotosIn):
    """Photos of the front and the nutrition table -> a draft (not saved); takes a few seconds."""
    try:
        d = llm.read_product(b.images)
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
        code = llm.read_barcode(b.image)
    except Exception as e:
        raise HTTPException(502, f"Das Foto konnte nicht gelesen werden: {e}") from e
    if not code or not products.valid_ean(code):
        raise HTTPException(422, "Kein Strichcode zu erkennen. Bitte die Nummer eintippen.")
    return {"ean": code}


class EstimateIn(BaseModel):
    name: RequiredText


@app.post("/api/products/estimate")
def estimate_food(b: EstimateIn):
    """A generic food without package ("Kartoffeln") -> a draft with values estimated by the model (not saved)."""
    try:
        draft = llm.food_draft(llm.estimate_food(b.name))
    except Exception as e:
        raise HTTPException(502, f"Die Werte konnten nicht geschätzt werden: {e}") from e
    if not draft or draft["kcal"] is None:
        raise HTTPException(422, f"Für „{b.name}“ lassen sich keine Werte schätzen.")
    return {"draft": draft}


@app.post("/api/products")
@app.post("/api/link/products")
def create_product(b: ProductIn, me: Person):
    return get_product(insert_product(b), me)


@app.get("/api/products/{pid}")
@app.get("/api/link/products/{pid}")
def product(pid: int, me: Person):
    return get_product(pid, me)


@app.put("/api/products/{pid}")
@app.put("/api/link/products/{pid}")
def update_product(pid: int, b: ProductIn, me: Person):
    """Changes the product; diary entries keep the values they were entered with."""
    get_product(pid)
    data = jpeg_of(b)
    with tx() as c:
        duplicate_ean(c, b.ean, pid)
        run(c, f"UPDATE products SET {','.join(k + '=?' for k in PRODUCT_COLUMNS)},portions=?,source=? WHERE id=?",
            *product_values(b), json.dumps([p.model_dump() for p in b.portions], ensure_ascii=False), b.source, pid)
        store_product_image(c, pid, data)
        p = product_out(run(c, "SELECT * FROM products WHERE id=?", pid)[0])
        # Recipes follow the product (unlike the diary): their items get its new name, picture and values.
        run(c, "UPDATE recipe_items SET name=?, brand=?, image=?, basis=? WHERE product_id=?",
            p["name"], p["brand"], p["image"], json.dumps({k: p[k] for k in BASIS_KEYS}, ensure_ascii=False), pid)
    return get_product(pid, me)


@app.delete("/api/products/{pid}")
@app.delete("/api/link/products/{pid}")
def delete_product(pid: int):
    """Delete a product for everyone; diary entries keep their copied values (without the picture)."""
    with tx() as c:
        if not c.execute("DELETE FROM products WHERE id=?", (pid,)).rowcount:
            raise HTTPException(404, "Produkt nicht gefunden")
        run(c, "DELETE FROM favorites WHERE product_id=?", pid)
        run(c, "DELETE FROM searched WHERE product_id=?", pid)
        run(c, "UPDATE entries SET product_id=NULL, image=NULL WHERE product_id=?", pid)
        run(c, "UPDATE recipe_items SET product_id=NULL, image=NULL WHERE product_id=?", pid)
    try:
        os.remove(f"{THUMBS}/p{pid}.jpg")
    except OSError:
        pass
    return {"ok": True}


# --- Favourites and recent items ----------------------------------------------------------------

@app.get("/api/favorites")
def favorites(me: Person):
    return [product_out(p) | {"favorite": True} for p in q(
        "SELECT p.* FROM favorites f JOIN products p ON p.id=f.product_id WHERE f.person_id=? "
        "ORDER BY p.name COLLATE NOCASE", me["id"])]


@app.put("/api/favorites/{pid}")
def add_favorite(pid: int, me: Person):
    get_product(pid)
    q("INSERT OR IGNORE INTO favorites(person_id, product_id) VALUES(?,?)", me["id"], pid)
    return {"ok": True}


@app.delete("/api/favorites/{pid}")
def remove_favorite(pid: int, me: Person):
    q("DELETE FROM favorites WHERE person_id=? AND product_id=?", me["id"], pid)
    return {"ok": True}


class SearchedIn(BaseModel):
    product_id: int


SEARCHED_KEPT = 10
RECENT_SHOWN = 20


@app.post("/api/searched")
def add_searched(b: SearchedIn, me: Person):
    """A product chosen from a search, for "Zuletzt gesucht"; only the last few are kept."""
    get_product(b.product_id)
    with tx() as c:
        run(c, "INSERT OR REPLACE INTO searched(person_id, product_id, at) VALUES(?,?,?)",
            me["id"], b.product_id, datetime.now().isoformat(timespec="milliseconds"))
        run(c, "DELETE FROM searched WHERE person_id=? AND product_id NOT IN "
               "(SELECT product_id FROM searched WHERE person_id=? ORDER BY at DESC LIMIT ?)", me["id"], me["id"], SEARCHED_KEPT)
    return {"ok": True}


@app.get("/api/recent")
def recent(me: Person, slot: Slot = "morning"):
    """entered: products and own recipes this person entered in this slot, most recent first, with the
    amount of the last entry ("+" adds it again); recipes have recipe=true. searched: products last
    chosen from a search."""
    # SQLite takes the bare columns of a max() group from the row with the maximum: the last entry.
    rows = q("SELECT product_id, recipe_id, amount, unit, portion, max(day || ' ' || time) AS last FROM entries "
             "WHERE person_id=? AND slot=? AND deleted=0 AND (product_id IS NOT NULL OR recipe_id IS NOT NULL) "
             "GROUP BY product_id, recipe_id ORDER BY last DESC LIMIT ?", me["id"], slot, RECENT_SHOWN)
    found = {("p", p["id"]): product_out(p) for p in q(
        f"SELECT * FROM products WHERE id IN ({','.join('?' * len(rows))})", *(r["product_id"] for r in rows))}
    found |= {("r", r["id"]): r for r in visible_recipes(me, [r["recipe_id"] for r in rows if r["recipe_id"]])}
    entered = [found[key] | {"last_amount": r["amount"], "last_unit": r["unit"], "last_portion": r["portion"]}
               for r in rows if (key := ("p", r["product_id"]) if r["product_id"] else ("r", r["recipe_id"])) in found]
    searched = q("SELECT p.* FROM searched s JOIN products p ON p.id=s.product_id WHERE s.person_id=? ORDER BY s.at DESC",
                 me["id"])
    return {"entered": entered, "searched": [product_out(p) for p in searched]}


# --- Diary (decision 0038) ----------------------------------------------------------------------

class EntryIn(BaseModel):
    """A product amount (product_id, amount, unit, portion), an amount of an own recipe (recipe_id; unit
    portion "Portion" or g), portions of an Essensplaner recipe (planner_recipe_id) or a quick entry (name and kcal, no product). slot None: from the time and the
    person's slot times."""
    day: date
    time: ClockTime
    slot: Slot | None = None
    product_id: int | None = None
    recipe_id: int | None = None
    planner_recipe_id: int | None = None
    amount: float | None = Field(None, gt=0, le=100000)
    unit: Unit = "g"
    portion: Text | None = None
    name: Text | None = None
    kcal: float | None = Field(None, ge=0, le=20000)
    protein: float | None = Field(None, ge=0, le=2000)
    carbs: float | None = Field(None, ge=0, le=2000)
    fat: float | None = Field(None, ge=0, le=2000)
    # The entry's "updated" this change was made from (the app sends it, decision 0045): if the entry has
    # changed since, on another device, the change is refused instead of overwriting the newer one.
    base: str | None = Field(None, max_length=40)


_last_stamp = [datetime.min]
_stamp_lock = threading.Lock()


def stamp():
    """An entry's "updated": to the microsecond and always later than the one before, so every change
    gives a new one (the app sends it back as base, decision 0045)."""
    with _stamp_lock:
        now = max(datetime.now(), _last_stamp[0] + timedelta(microseconds=1))
        _last_stamp[0] = now
    return now.isoformat(timespec="microseconds")


ENTRY_COLUMNS = ("person_id", "day", "time", "slot", "product_id", "recipe_id", "planner_recipe_id", "plan_id", "name", "brand",
                 "image", "amount", "unit", "portion", "grams", "basis", *products.NUTRIENTS)
BASIS_KEYS = (*products.NUTRIENTS, "portions", "piece_grams", "package_grams")


def entry_out(e):
    e = dict(e)
    e["basis"] = json.loads(e["basis"]) if e.get("basis") else None
    e.pop("person_id", None)
    e["deleted"] = bool(e["deleted"])
    return e


def own_entry(c, me, eid):
    rows = run(c, "SELECT * FROM entries WHERE id=? AND person_id=?", eid, me["id"])
    return rows[0] if rows else None


def entry_values(b: EntryIn, me, old):
    """Column values of an entry. A product's values are copied when it is first entered; later changes
    of the amount scale this copy, so editing the product doesn't rewrite the diary."""
    slot = b.slot or slot_at(b.time, profile_of(me["id"]))
    source = (b.product_id, b.recipe_id, b.planner_recipe_id)
    if sum(x is not None for x in source) > 1:
        raise HTTPException(400, "Ein Eintrag ist ein Produkt oder ein Rezept, nicht beides.")
    plan_id = old["plan_id"] if old else None  # recorded with "Gegessen?" in the Essensplaner: stays so
    # Neither product nor recipe: a quick entry, unless the entry has a copy of values to scale (its
    # product or recipe was deleted meanwhile).
    if source == (None, None, None) and not (old and old["basis"] and b.amount is not None):
        if not b.name or b.kcal is None:
            raise HTTPException(400, "Ein Schnelleintrag braucht einen Namen und kcal.")
        totals = {k: getattr(b, k, None) for k in products.NUTRIENTS}
        return dict(person_id=me["id"], day=b.day.isoformat(), time=b.time, slot=slot, product_id=None, recipe_id=None,
                    planner_recipe_id=None, plan_id=plan_id, name=b.name, brand=None, image=None, amount=None, unit=None,
                    portion=None, grams=None, basis=None, **{k: None if v is None else round(v, 1) for k, v in totals.items()})
    if b.amount is None:
        raise HTTPException(400, "Bitte eine Menge angeben.")
    same = old and old["basis"] and (old["product_id"], old["recipe_id"], old["planner_recipe_id"]) == source
    if same:
        basis, name, brand, image = json.loads(old["basis"]), old["name"], old["brand"], old["image"]
    elif b.planner_recipe_id is not None:
        r = planner_recipe(b.planner_recipe_id)
        basis, name, brand, image = r["basis"], r["name"], None, r["image"]
    elif b.recipe_id is not None:
        r = get_recipe(b.recipe_id, me)
        basis, name, brand, image = r["basis"], r["name"], None, None
    else:
        p = get_product(b.product_id)
        basis, name, brand, image = {k: p[k] for k in BASIS_KEYS}, p["name"], p["brand"], p["image"]
    if basis.get("kcal") is None:
        raise HTTPException(400, f"Für „{name}“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")
    per_unit = products.unit_grams(basis, b.unit, b.portion)
    if not per_unit:
        raise HTTPException(400, "Für diese Einheit ist kein Gewicht bekannt.")
    grams = round(b.amount * per_unit, 1)
    return dict(person_id=me["id"], day=b.day.isoformat(), time=b.time, slot=slot, product_id=b.product_id,
                recipe_id=b.recipe_id, planner_recipe_id=b.planner_recipe_id, plan_id=plan_id, name=name, brand=brand,
                image=image, amount=b.amount, unit=b.unit, portion=b.portion if b.unit == "portion" else None,
                grams=None if basis.get("per_portion") else grams, basis=json.dumps(basis, ensure_ascii=False),
                **products.values_of(basis, grams))


@app.put("/api/entries/{eid}")
def put_entry(eid: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{8,64}$")], b: EntryIn, me: Person):
    """Create or change an entry; the id is made by the app. Sending the same entry again changes nothing.
    A deleted entry comes back (undo), unless the change was made from an older state (base): then it
    was changed or deleted on another device meanwhile, and the newer state wins (409)."""
    with tx(immediate=True) as c:
        if run(c, "SELECT 1 FROM entries WHERE id=? AND person_id<>?", eid, me["id"]):
            raise HTTPException(409, "Diese Eintrags-ID ist schon vergeben.")
        old = own_entry(c, me, eid)
        v = entry_values(b, me, old)
        if old and not old["deleted"] and all(v[k] == old[k] for k in ENTRY_COLUMNS):
            return entry_out(old)  # sent again (the answer got lost): nothing to do
        if old and b.base is not None and b.base != old["updated"]:
            raise HTTPException(409, "Der Eintrag wurde inzwischen auf einem anderen Gerät "
                                     + ("gelöscht." if old["deleted"] else "geändert."))
        now = stamp()
        try:
            run(c, f"INSERT INTO entries(id,{','.join(ENTRY_COLUMNS)},deleted,updated) VALUES(?,{','.join('?' * len(ENTRY_COLUMNS))},0,?) "
                   f"ON CONFLICT(id) DO UPDATE SET {','.join(f'{k}=excluded.{k}' for k in ENTRY_COLUMNS)},deleted=0,updated=excluded.updated",
                eid, *(v[k] for k in ENTRY_COLUMNS), now)
        except sqlite3.IntegrityError:  # brought back while the plan entry was recorded again
            raise HTTPException(409, "Diese Mahlzeit ist schon als gegessen eingetragen.") from None
        return entry_out(own_entry(c, me, eid))


@app.delete("/api/entries/{eid}")
@app.delete("/api/link/entries/{eid}")
def delete_entry(eid: str, me: Person):
    """Marks the entry deleted (undo: bulk restore). Deleting twice is fine."""
    q("UPDATE entries SET deleted=1, updated=? WHERE id=? AND person_id=?", stamp(), eid, me["id"])
    return {"ok": True}


class BulkIn(BaseModel):
    """move: to day and/or slot. copy: to day (and slot), as new entries with new_ids (made by the app,
    one per id). delete / restore: mark deleted or bring back."""
    action: Literal["move", "copy", "delete", "restore"]
    ids: list[EntryId] = Field(min_length=1, max_length=500)
    day: date | None = None
    slot: Slot | None = None
    new_ids: list[EntryId] | None = Field(None, max_length=500)


@app.post("/api/entries/bulk")
def bulk(b: BulkIn, me: Person):
    now = stamp()
    with tx(immediate=True) as c:
        rows = {e["id"]: e for e in run(c, f"SELECT * FROM entries WHERE person_id=? AND id IN ({','.join('?' * len(b.ids))})",
                                        me["id"], *b.ids)}
        if b.action in ("delete", "restore"):
            for eid in rows:  # a meal recorded with "Gegessen?" comes back only if it wasn't recorded again
                run(c, "UPDATE entries SET deleted=?, updated=? WHERE id=? AND NOT (?=0 AND plan_id IS NOT NULL AND EXISTS("
                       "SELECT 1 FROM entries x WHERE x.person_id=entries.person_id AND x.plan_id=entries.plan_id AND x.deleted=0))",
                    int(b.action == "delete"), now, eid, int(b.action == "delete"))
            back = run(c, f"SELECT * FROM entries WHERE deleted=0 AND updated=? AND id IN ({','.join('?' * len(rows))})",
                       now, *rows) if b.action == "restore" and rows else []
            return {"changed": len(rows), "entries": [entry_out(e) for e in back]}
        if b.action == "move":
            if not b.day and not b.slot:
                raise HTTPException(400, "Bitte einen Tag oder eine Mahlzeit wählen.")
            for e in rows.values():
                run(c, "UPDATE entries SET day=?, slot=?, updated=? WHERE id=?",
                    b.day.isoformat() if b.day else e["day"], b.slot or e["slot"], now, e["id"])
            changed = list(rows)
        else:
            if not b.day:
                raise HTTPException(400, "Bitte einen Tag wählen.")
            if not b.new_ids or len(b.new_ids) != len(b.ids) or len(set(b.new_ids)) != len(b.new_ids):
                raise HTTPException(400, "Für jede Kopie wird eine neue ID gebraucht.")
            changed = []
            for old_id, new_id in zip(b.ids, b.new_ids):
                e = rows.get(old_id)
                taken = run(c, "SELECT person_id FROM entries WHERE id=?", new_id)
                if not e or e["deleted"] or taken:  # already copied (sent twice) or nothing to copy
                    if taken and taken[0]["person_id"] == me["id"]:
                        changed.append(new_id)
                    continue
                copy = {**e, "day": b.day.isoformat(), "slot": b.slot or e["slot"], "plan_id": None}
                run(c, f"INSERT INTO entries(id,{','.join(ENTRY_COLUMNS)},deleted,updated) VALUES(?,{','.join('?' * len(ENTRY_COLUMNS))},0,?)",
                    new_id, *(copy[k] for k in ENTRY_COLUMNS), now)
                changed.append(new_id)
        entries = run(c, f"SELECT * FROM entries WHERE id IN ({','.join('?' * len(changed))})", *changed) if changed else []
    return {"changed": len(changed), "entries": [entry_out(e) for e in entries]}


def totals(entries):
    """Sum per nutrient; a nutrient unknown for an entry counts as 0 (the app shows kcal and macros)."""
    return {k: round(sum(e[k] or 0 for e in entries), 1) for k in products.NUTRIENTS}


@app.get("/api/diary")
def diary(day: date, me: Person):
    """One day of this person: entries by time, sums per slot and day, goals and slot times."""
    entries = [entry_out(e) for e in q("SELECT * FROM entries WHERE person_id=? AND day=? AND deleted=0 ORDER BY time, rowid",
                                       me["id"], day.isoformat())]
    profile = profile_of(me["id"])
    return {
        "day": day.isoformat(),
        "entries": entries,
        "slots": {s: totals([e for e in entries if e["slot"] == s]) for s in SLOTS},
        "totals": totals(entries),
        "goals": profile["goals"],
        "noon_from": profile["noon_from"],
        "evening_from": profile["evening_from"],
    }


ENTRIES_MAX_DAYS = 92


@app.get("/api/entries")
def entries_between(me: Person, start: Annotated[date, Query(alias="from")], end: Annotated[date, Query(alias="to")]):
    """This person's entries (not deleted) from one day to another, for the copy on the phone (decision 0041)."""
    if end < start or (end - start).days >= ENTRIES_MAX_DAYS:
        raise HTTPException(400, f"Bitte höchstens {ENTRIES_MAX_DAYS} Tage auf einmal.")
    return [entry_out(e) for e in q("SELECT * FROM entries WHERE person_id=? AND day BETWEEN ? AND ? AND deleted=0 "
                                    "ORDER BY day, time, rowid", me["id"], start.isoformat(), end.isoformat())]


@app.get("/api/week")
def week(day: date, me: Person):
    """The week (Monday to Sunday) around day: sums per day and for the week, and the day goals."""
    start = day - timedelta(days=day.weekday())
    days = [(start + timedelta(days=n)).isoformat() for n in range(7)]
    entries = q("SELECT day, " + ",".join(products.NUTRIENTS) + " FROM entries WHERE person_id=? AND day BETWEEN ? AND ? "
                "AND deleted=0", me["id"], days[0], days[-1])
    per_day = [[e for e in entries if e["day"] == d] for d in days]
    return {
        "start": days[0],
        "days": [{"day": d, "count": len(es), **totals(es)} for d, es in zip(days, per_day)],
        "totals": totals(entries),
        "goals": profile_of(me["id"])["goals"],
    }


# --- Persons and own recipes (decision 0039) ------------------------------------------------------

@app.get("/api/persons")
def persons(me: Person):
    """The other persons of this installation (opened the tracker at least once), to share recipes with."""
    return q("SELECT id, name FROM persons WHERE id<>? ORDER BY name COLLATE NOCASE", me["id"])


class RecipeItemIn(BaseModel):
    """A product amount. product_id None: keep item number `item` of the saved recipe as it is (its
    product was deleted)."""
    product_id: int | None = None
    item: int | None = None
    amount: float = Field(gt=0, le=100000)
    unit: Unit = "g"
    portion: Text | None = None


class RecipeIn(BaseModel):
    name: RequiredText
    servings: float = Field(1, gt=0, le=100)
    total_grams: float | None = Field(None, gt=0, le=100000)
    items: list[RecipeItemIn] = Field(min_length=1, max_length=100)


class SharingIn(BaseModel):
    """all: everyone in this installation; else the persons listed (empty: private)."""
    all: bool = False
    persons: list[Annotated[str, StringConstraints(max_length=200)]] = Field(default_factory=list, max_length=100)


VISIBLE = "(r.owner_id=? OR r.shared_all=1 OR EXISTS(SELECT 1 FROM recipe_shares s WHERE s.recipe_id=r.id AND s.person_id=?))"
PORTION = "Portion"  # the unit name of a recipe's portion in the diary


def recipe_out(r, items, me, shares=()):
    """A recipe with its values: totals, per portion, and basis (per 100 g, as a product's, for the diary)."""
    vals = [products.values_of(i["basis"], i["grams"]) for i in items]
    total = {k: round(sum(v[k] or 0 for v in vals), 1) for k in products.NUTRIENTS}
    grams = r["total_grams"] or round(sum(i["grams"] for i in items), 1)
    portion_grams = round(grams / r["servings"], 1) if grams else None
    per100 = {k: round(total[k] * 100 / grams, 3) if grams else None for k in products.NUTRIENTS}
    mine = r["owner_id"] == me["id"]
    return {
        "id": r["id"], "recipe": True, "name": r["name"], "servings": r["servings"], "total_grams": r["total_grams"],
        "grams": grams, "portion_grams": portion_grams, "owner": {"id": r["owner_id"], "name": r["owner_name"]},
        "mine": mine, "shared_all": bool(r["shared_all"]), "shared_with": list(shares) if mine else [],
        "favorite": bool(r["favorite"]), "updated": r["updated"],
        "totals": total, "per_portion": {k: round(total[k] / r["servings"], 1) for k in products.NUTRIENTS},
        "basis": {**per100, "portions": [{"name": PORTION, "grams": portion_grams}] if portion_grams else [],
                  "piece_grams": None, "package_grams": None},
        "items": [{**{k: i[k] for k in ("pos", "product_id", "name", "brand", "image", "amount", "unit", "portion", "grams", "basis")},
                   **v} for i, v in zip(items, vals)],
    }


def visible_recipes(me, ids=None):
    """The recipes this person may see (own and shared with them), or only those of ids."""
    if ids is not None and not ids:
        return []
    only = f" AND r.id IN ({','.join('?' * len(ids))})" if ids else ""
    rows = q("SELECT r.*, coalesce(p.name, 'Unbekannt') owner_name, "
             "EXISTS(SELECT 1 FROM recipe_favorites f WHERE f.recipe_id=r.id AND f.person_id=?) favorite "
             f"FROM recipes r LEFT JOIN persons p ON p.id=r.owner_id WHERE {VISIBLE}{only} ORDER BY r.name COLLATE NOCASE",
             me["id"], me["id"], me["id"], *(ids or ()))
    if not rows:
        return []
    marks = ",".join("?" * len(rows))
    items, shares = {}, {}
    for i in q(f"SELECT * FROM recipe_items WHERE recipe_id IN ({marks}) ORDER BY recipe_id, pos", *(r["id"] for r in rows)):
        items.setdefault(i["recipe_id"], []).append({**i, "basis": json.loads(i["basis"])})
    for s in q(f"SELECT recipe_id, person_id FROM recipe_shares WHERE recipe_id IN ({marks})", *(r["id"] for r in rows)):
        shares.setdefault(s["recipe_id"], []).append(s["person_id"])
    return [recipe_out(r, items.get(r["id"], []), me, shares.get(r["id"], ())) for r in rows]


def get_recipe(rid, me, own=False):
    found = visible_recipes(me, [rid])
    if not found:
        raise HTTPException(404, "Rezept nicht gefunden")
    if own and not found[0]["mine"]:
        raise HTTPException(403, f"Nur {found[0]['owner']['name']} kann dieses Rezept ändern.")
    return found[0]


def item_rows(b: RecipeIn, old):
    """Column values of the items: products as they are now; an item without product as it was saved."""
    rows = []
    for pos, i in enumerate(b.items):
        if i.product_id is None:
            kept = next((o for o in old if o["pos"] == i.item and o["product_id"] is None), None)
            if not kept:
                raise HTTPException(400, "Bitte für jede Zutat ein Produkt wählen.")
            name, brand, image, basis = kept["name"], kept["brand"], kept["image"], kept["basis"]
        else:
            p = get_product(i.product_id)
            name, brand, image, basis = p["name"], p["brand"], p["image"], {k: p[k] for k in BASIS_KEYS}
        if basis.get("kcal") is None:
            raise HTTPException(400, f"Für „{name}“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")
        per_unit = products.unit_grams(basis, i.unit, i.portion)
        if not per_unit:
            raise HTTPException(400, f"Für „{name}“ ist für diese Einheit kein Gewicht bekannt.")
        rows.append((pos, i.product_id, name, brand, image, i.amount, i.unit, i.portion if i.unit == "portion" else None,
                     round(i.amount * per_unit, 1), json.dumps(basis, ensure_ascii=False)))
    return rows


def save_items(c, rid, rows):
    run(c, "DELETE FROM recipe_items WHERE recipe_id=?", rid)
    for row in rows:
        run(c, "INSERT INTO recipe_items(recipe_id,pos,product_id,name,brand,image,amount,unit,portion,grams,basis) "
               "VALUES(?,?,?,?,?,?,?,?,?,?,?)", rid, *row)


@app.get("/api/recipes")
def list_recipes(me: Person, text: Annotated[str, Query(alias="q", max_length=200)] = ""):
    """Own recipes and those shared with this person, by name; with ?q= those containing every word."""
    words = [w.casefold() for w in text.split()]
    return [r for r in visible_recipes(me) if all(w in r["name"].casefold() for w in words)]


@app.get("/api/recipes/{rid}")
def recipe(rid: int, me: Person):
    return get_recipe(rid, me)


@app.post("/api/recipes")
def create_recipe(b: RecipeIn, me: Person):
    """A new recipe; private to its creator until shared."""
    rows = item_rows(b, [])
    now = datetime.now().isoformat(timespec="seconds")
    with tx() as c:
        rid = run(c, "INSERT INTO recipes(owner_id,name,servings,total_grams,shared_all,created,updated) VALUES(?,?,?,?,0,?,?)",
                  me["id"], b.name, b.servings, b.total_grams, now, now)
        save_items(c, rid, rows)
    return get_recipe(rid, me)


@app.put("/api/recipes/{rid}")
def update_recipe(rid: int, b: RecipeIn, me: Person):
    """Only the creator changes a recipe; diary entries keep the values they were entered with."""
    old = get_recipe(rid, me, own=True)
    old_items = [{**i, "basis": json.loads(i["basis"])} for i in q("SELECT * FROM recipe_items WHERE recipe_id=?", rid)]
    rows = item_rows(b, old_items)
    with tx(immediate=True) as c:
        if not run(c, "SELECT 1 FROM recipes WHERE id=?", rid):  # deleted meanwhile (by its creator on another device)
            raise HTTPException(404, "Rezept nicht gefunden")
        run(c, "UPDATE recipes SET name=?, servings=?, total_grams=?, updated=? WHERE id=?",
            b.name, b.servings, b.total_grams, datetime.now().isoformat(timespec="seconds"), old["id"])
        save_items(c, rid, rows)
    return get_recipe(rid, me)


@app.delete("/api/recipes/{rid}")
def delete_recipe(rid: int, me: Person):
    """Delete for everyone it is shared with; diary entries keep their values."""
    get_recipe(rid, me, own=True)
    with tx() as c:
        for table in ("recipe_items", "recipe_shares", "recipe_favorites"):
            run(c, f"DELETE FROM {table} WHERE recipe_id=?", rid)
        run(c, "DELETE FROM recipes WHERE id=?", rid)
        run(c, "UPDATE entries SET recipe_id=NULL WHERE recipe_id=?", rid)
    return {"ok": True}


@app.put("/api/recipes/{rid}/sharing")
def share_recipe(rid: int, b: SharingIn, me: Person):
    """With everyone in this installation, with chosen persons, or private again. Never beyond this HA."""
    get_recipe(rid, me, own=True)
    wanted = set(b.persons) - {me["id"]}
    known = {p["id"] for p in persons(me)}
    if wanted - known:
        raise HTTPException(400, "Unbekannte Person.")
    with tx() as c:
        run(c, "UPDATE recipes SET shared_all=? WHERE id=?", int(b.all), rid)
        run(c, "DELETE FROM recipe_shares WHERE recipe_id=?", rid)
        for pid in sorted(wanted):
            run(c, "INSERT INTO recipe_shares(recipe_id, person_id) VALUES(?,?)", rid, pid)
    return get_recipe(rid, me)


@app.post("/api/recipes/{rid}/copy")
def copy_recipe(rid: int, me: Person):
    """"Als eigenes Rezept kopieren": a private copy to change; the own one gets "(Kopie)" in its name."""
    r = get_recipe(rid, me)
    now = datetime.now().isoformat(timespec="seconds")
    with tx() as c:
        new = run(c, "INSERT INTO recipes(owner_id,name,servings,total_grams,shared_all,created,updated) VALUES(?,?,?,?,0,?,?)",
                  me["id"], f"{r['name']} (Kopie)"[:200] if r["mine"] else r["name"], r["servings"], r["total_grams"], now, now)
        run(c, "INSERT INTO recipe_items(recipe_id,pos,product_id,name,brand,image,amount,unit,portion,grams,basis) "
               "SELECT ?,pos,product_id,name,brand,image,amount,unit,portion,grams,basis FROM recipe_items WHERE recipe_id=?", new, rid)
    return get_recipe(new, me)


@app.put("/api/recipes/{rid}/favorite")
def add_recipe_favorite(rid: int, me: Person):
    get_recipe(rid, me)
    q("INSERT OR IGNORE INTO recipe_favorites(person_id, recipe_id) VALUES(?,?)", me["id"], rid)
    return {"ok": True}


@app.delete("/api/recipes/{rid}/favorite")
def remove_recipe_favorite(rid: int, me: Person):
    q("DELETE FROM recipe_favorites WHERE person_id=? AND recipe_id=?", me["id"], rid)
    return {"ok": True}


# --- With the Essensplaner (decision 0042) --------------------------------------------------------
# Its recipes appear under Rezepte ("aus dem Essensplaner"), "Gegessen?" in its planner records a
# portion here, and it keeps its ingredient links to the products here. It calls api/link/... over the
# internal network; the tracker calls its api/link/recipes.

THUMB_NAME = r"^[A-Za-z0-9._-]{1,100}$"


def portion_basis(per_portion):
    """A basis whose "100 g" are one portion (per_portion): the diary scales it like a product's, but
    shows no grams, since the weight of a portion isn't known."""
    return {**{k: per_portion.get(k) for k in products.NUTRIENTS}, "portions": [{"name": PORTION, "grams": 100}],
            "piece_grams": None, "package_grams": None, "per_portion": True}


def planner_image(thumbnail):
    """The Essensplaner's picture, through the tracker (the browser only reaches the tracker)."""
    return "planner/" + thumbnail if (thumbnail or "").startswith("thumbs/") else None


def planner_out(r):
    """An Essensplaner recipe as the tracker lists it: values per portion and a basis for the diary."""
    n = r["nutrition"]
    per = {k: n.get(k) for k in products.MACROS}
    return {"id": r["id"], "planner": True, "name": r["title"], "brand": None, "image": planner_image(r.get("thumbnail")),
            "servings": r["servings"], "collection": r.get("collection"), "estimated": n.get("basis") == "estimate",
            "per_portion": {**dict.fromkeys(products.NUTRIENTS), **per}, "basis": portion_basis(per)}


def planner_call(method, path, **kwargs):
    try:
        r = PLANNER.call(method, path, **kwargs)
    except link.Unavailable:
        raise HTTPException(502, "Der Essensplaner ist gerade nicht erreichbar.") from None
    if not r.ok:
        detail = r.json().get("detail") if r.headers.get("content-type", "").startswith("application/json") else None
        raise HTTPException(r.status_code, detail or "Der Essensplaner hat die Anfrage abgelehnt.")
    return r


def planner_recipe(rid):
    return planner_out(planner_call("GET", f"/api/link/recipes/{rid}").json())


@app.get("/api/planner/recipes")
def planner_recipes(text: Annotated[str, Query(alias="q", max_length=200)] = ""):
    """The Essensplaner's recipes with known kcal, by title; [] without the Essensplaner."""
    if not PLANNER.available():
        return []
    words = [w.casefold() for w in text.split()]
    found = [planner_out(r) for r in planner_call("GET", "/api/link/recipes").json()]
    return [r for r in found if all(w in r["name"].casefold() for w in words)]


@app.get("/api/planner/recipes/{rid}")
def planner_recipe_one(rid: int):
    return planner_recipe(rid)


@app.get("/planner/thumbs/{name}")
def planner_thumb(name: Annotated[str, Path(pattern=THUMB_NAME)]):
    try:
        r = PLANNER.call("GET", f"/thumbs/{name}")
    except link.Unavailable:
        raise HTTPException(404, "Bild nicht gefunden") from None
    if not r.ok:
        raise HTTPException(404, "Bild nicht gefunden")
    return Response(r.content, media_type=r.headers.get("content-type", "image/jpeg"), headers={"Cache-Control": "no-cache"})


MEAL_SLOTS = {"Frühstück": "morning", "Mittag": "noon", "Abend": "evening"}  # the Essensplaner's meals
SLOT_TIME = {"morning": "08:00", "noon": "12:30", "evening": "19:00"}  # for days other than today


class EatenIn(BaseModel):
    """Portions of a planned meal (plan_id; None from the cooking mode), eaten by the HA user the
    Essensplaner forwards. recipe_id: the Essensplaner's recipe (None for a plan entry without recipe).
    Values per portion; kcal is needed."""
    plan_id: int | None = None
    recipe_id: int | None = None
    day: date
    meal: Literal["Frühstück", "Mittag", "Abend"] | None = None
    name: RequiredText
    thumbnail: Text | None = None
    portions: float = Field(1, gt=0, le=20)
    kcal: float = Field(ge=0, le=20000)
    protein: float | None = Field(None, ge=0, le=2000)
    carbs: float | None = Field(None, ge=0, le=2000)
    fat: float | None = Field(None, ge=0, le=2000)


@app.post("/api/link/eaten")
def record_eaten(b: EatenIn, me: Person):
    """A diary entry for "Gegessen?"; a plan entry already recorded for this person gives that entry (also
    for a double tap or a retry at the same moment: checked and inserted in one transaction)."""
    if b.day == date.today():
        clock = datetime.now().strftime("%H:%M")
        slot = MEAL_SLOTS.get(b.meal) or slot_at(clock, profile_of(me["id"]))
    else:
        slot = MEAL_SLOTS.get(b.meal, "evening")
        clock = SLOT_TIME[slot]
    basis = portion_basis({k: getattr(b, k) for k in products.MACROS})
    v = dict(person_id=me["id"], day=b.day.isoformat(), time=clock, slot=slot, product_id=None, recipe_id=None,
             planner_recipe_id=b.recipe_id, plan_id=b.plan_id, name=b.name, brand=None, image=planner_image(b.thumbnail),
             amount=b.portions, unit="portion", portion=PORTION, grams=None, basis=json.dumps(basis, ensure_ascii=False),
             **products.values_of(basis, b.portions * 100))
    eid = str(uuid.uuid4())
    with tx(immediate=True) as c:
        if b.plan_id is not None and (done := run(c, "SELECT * FROM entries WHERE person_id=? AND plan_id=? AND deleted=0", me["id"], b.plan_id)):
            return entry_out(done[0])
        run(c, f"INSERT INTO entries(id,{','.join(ENTRY_COLUMNS)},deleted,updated) VALUES(?,{','.join('?' * len(ENTRY_COLUMNS))},0,?)",
            eid, *(v[k] for k in ENTRY_COLUMNS), stamp())
        return entry_out(own_entry(c, me, eid))


@app.get("/api/link/eaten")
def eaten(me: Person, plans: Annotated[str, Query(max_length=4000, pattern=r"^[0-9,]*$")] = ""):
    """{plan id: entry id} of the given plan entries this person recorded (and didn't delete)."""
    ids = [int(x) for x in plans.split(",") if x][:500]
    if not ids:
        return {}
    rows = q(f"SELECT id, plan_id FROM entries WHERE person_id=? AND deleted=0 AND plan_id IN ({','.join('?' * len(ids))})",
             me["id"], *ids)
    return {str(r["plan_id"]): r["id"] for r in rows}


class MovedProductIn(ProductIn):
    ref: int  # the product's id in the Essensplaner


class MoveIn(BaseModel):
    products: list[MovedProductIn] = Field(max_length=500)


@app.post("/api/link/products/import")
def import_products(b: MoveIn):
    """The Essensplaner's products, moved here once: {ids: {its id: id here}}. A product with the same EAN
    (or without EAN, the same name and brand) is already here and is used as it is."""
    ids = {}
    for p in b.products:
        same = (q("SELECT id FROM products WHERE ean=?", p.ean) if p.ean else
                q("SELECT id FROM products WHERE ean IS NULL AND name=? COLLATE NOCASE AND coalesce(brand,'')=? COLLATE NOCASE",
                  p.name, p.brand or ""))
        if same:
            ids[str(p.ref)] = same[0]["id"]
            continue
        p = p.model_copy(update={"image_url": None})
        try:
            ids[str(p.ref)] = insert_product(p)
        except HTTPException:  # a broken picture: the product comes without it
            ids[str(p.ref)] = insert_product(p.model_copy(update={"photo": None}))
    return {"ids": ids}


# --- Sensors in Home Assistant (decision 0043) -----------------------------------------------------

def sensor_persons():
    return q("SELECT s.person_id id, s.key, coalesce(p.name, 'Unbekannt') name FROM ha_sensors s "
             "LEFT JOIN persons p ON p.id=s.person_id ORDER BY s.key")


def sensor_day(pid):
    """Today of a person for the sensors: sums of kcal and macros, goals, number of entries, latest weight."""
    day = date.today().isoformat()
    rows = q("SELECT kcal, protein, carbs, fat FROM entries WHERE person_id=? AND day=? AND deleted=0", pid, day)
    profile = profile_of(pid)
    w = q("SELECT day, value FROM measurements WHERE person_id=? AND kind='weight' ORDER BY day DESC LIMIT 1", pid)
    return {"day": day, "totals": {k: sum(r[k] or 0 for r in rows) for k in products.MACROS}, "goals": profile["goals"],
            "entries": len(rows),
            "weight": {"value": w[0]["value"], "day": w[0]["day"], "bmi": bmi(w[0]["value"], profile["height_cm"])} if w else None}


class SensorsIn(BaseModel):
    on: bool


@app.put("/api/sensors")
def set_sensors(b: SensorsIn, me: Person):
    """Show (or no longer show) this person's day as HA sensors; every HA user can read them."""
    if b.on:
        if SENSORS is None:
            raise HTTPException(400, "Sensoren gibt es nur, wenn das Add-on in Home Assistant läuft.")
        if not me["identified"]:
            raise HTTPException(400, "Ohne Home-Assistant-Benutzer gibt es keine Sensoren.")
        if not q("SELECT 1 FROM ha_sensors WHERE person_id=?", me["id"]):
            key = SENSORS.key_for(me, set())  # asks HA, so outside the transaction
            with tx(immediate=True) as c:  # two quick taps, or two persons with the same name at once
                taken = {r["key"] for r in run(c, "SELECT key FROM ha_sensors WHERE person_id<>?", me["id"])}
                key = ha_sensors.unique_key(key, taken)
                run(c, "INSERT INTO ha_sensors(person_id, key) VALUES(?,?) ON CONFLICT(person_id) DO NOTHING", me["id"], key)
    else:
        with tx(immediate=True) as c:
            row = run(c, "SELECT key FROM ha_sensors WHERE person_id=?", me["id"])
            run(c, "DELETE FROM ha_sensors WHERE person_id=?", me["id"])
        if row and SENSORS:
            SENSORS.forget(row[0]["key"])
    return sensors_of(me["id"])


# --- Body measurements and Bericht (decision 0040) -------------------------------------------------

Kind = Literal["weight", "hip", "waist"]
MEASURE_RANGE = {"weight": (20, 400), "hip": (30, 300), "waist": (30, 300)}  # kg, cm, cm
MEASURE_NAME = {"weight": "Gewicht", "hip": "Hüfte", "waist": "Taille"}


class MeasurementIn(BaseModel):
    value: float = Field(gt=0, le=1000)


def bmi(weight, height_cm):
    return round(weight / (height_cm / 100) ** 2, 1) if weight and height_cm else None


def check_day(day: date):
    if day > date.today():
        raise HTTPException(400, "Messungen in der Zukunft gehen nicht.")


@app.put("/api/measurements/{kind}/{day}")
def put_measurement(kind: Kind, day: date, b: MeasurementIn, me: Person):
    """Sets the value of a day (one per kind and day); sending it again changes nothing."""
    check_day(day)
    low, high = MEASURE_RANGE[kind]
    if not low <= b.value <= high:
        unit = "kg" if kind == "weight" else "cm"
        raise HTTPException(400, f"{MEASURE_NAME[kind]} muss zwischen {low} und {high} {unit} liegen.")
    q("INSERT INTO measurements(person_id, kind, day, value, updated) VALUES(?,?,?,?,?) "
      "ON CONFLICT(person_id, kind, day) DO UPDATE SET value=excluded.value, updated=excluded.updated",
      me["id"], kind, day.isoformat(), round(b.value, 2), datetime.now().isoformat(timespec="seconds"))
    return {"kind": kind, "day": day.isoformat(), "value": round(b.value, 2)}


@app.delete("/api/measurements/{kind}/{day}")
def delete_measurement(kind: Kind, day: date, me: Person):
    q("DELETE FROM measurements WHERE person_id=? AND kind=? AND day=?", me["id"], kind, day.isoformat())
    return {"ok": True}


@app.get("/api/report")
def report(me: Person, kind: Kind = "weight", days: Annotated[int, Query(ge=7, le=3660)] = 30):
    """The Bericht of one kind: values of the last `days` days (oldest first) with the change to the value
    before and, for weight, the BMI; the latest value overall; for weight start, target and progress.
    start: the start weight of the profile, else the first weight entered."""
    rows = q("SELECT day, value FROM measurements WHERE person_id=? AND kind=? ORDER BY day", me["id"], kind)
    profile = profile_of(me["id"])
    since = (date.today() - timedelta(days=days)).isoformat()
    values, before = [], None
    for r in rows:
        if r["day"] >= since:
            values.append({"day": r["day"], "value": r["value"],
                           "change": None if before is None else round(r["value"] - before, 2),
                           "bmi": bmi(r["value"], profile["height_cm"]) if kind == "weight" else None})
        before = r["value"]
    latest = rows[-1] if rows else None
    out = {"kind": kind, "days": days, "since": since, "values": values, "latest": latest,
           "first": rows[0] if rows else None, "height_cm": profile["height_cm"]}
    if kind == "weight":
        start = profile["start_weight"] or (rows[0]["value"] if rows else None)
        target = profile["target_weight"]
        current = latest["value"] if latest else None
        progress = None
        if start is not None and target is not None and current is not None and start != target:
            progress = round(max(0.0, min(1.0, (start - current) / (start - target))) * 100)
        out |= {"start": start, "target": target, "bmi": bmi(current, profile["height_cm"]),
                "since_start": None if start is None or current is None else round(current - start, 2),
                "to_target": None if target is None or current is None else round(current - target, 2),
                "progress": progress}
    return out


app.mount("/thumbs", StaticFiles(directory=THUMBS), name="thumbs")
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
