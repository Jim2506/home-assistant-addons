"""Ernährungstagebuch: FastAPI app with SQLite (decisions 0037, 0038).

Persons are the HA users that open the tracker (ingress user headers). Diary, goals, favourites
and the recently searched products are private per person; products are shared.
"""
import base64
import json
import logging
import mimetypes
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime
from typing import Annotated, Literal
from urllib.parse import urlparse

import requests
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints, field_validator

# Add-on options must be in the environment before llm is imported (it reads ANTHROPIC_MODEL).
try:
    OPTS = json.load(open("/data/options.json"))
except Exception:
    OPTS = {}
if OPTS.get("anthropic_api_key"):
    os.environ["ANTHROPIC_API_KEY"] = OPTS["anthropic_api_key"]
if OPTS.get("model"):
    os.environ["ANTHROPIC_MODEL"] = OPTS["model"]
from app import llm, products  # noqa: E402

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
def tx():
    """One connection, one transaction: commit on success, roll back on error."""
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        with c:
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
)

# Versioned via PRAGMA user_version as in the Essensplaner (decision 0025). Append only; SCHEMA stays
# as the tables were at version 0.
MIGRATIONS = ()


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

app = FastAPI()


@app.middleware("http")
async def revalidate_static(request: Request, call_next):
    """Frontend files and pictures: always revalidate, so phones never mix modules of two versions."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-cache")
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
    "q": "Suche", "pid": "Produkt",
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
# browser sends. Without them (local development, tests without headers) everything belongs to one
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


@app.get("/api/profile")
def get_profile(me: Person):
    return {"person": me, "llm": llm.available(), **profile_of(me["id"])}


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
    url = urlparse(b.image_url or "")
    if url.scheme != "https" or not (url.hostname or "").endswith(IMAGE_HOSTS):
        return None
    try:
        img = requests.get(b.image_url, timeout=20, headers={"User-Agent": products.USER_AGENT})
        img.raise_for_status()
    except requests.RequestException:
        return None  # the product is saved without picture
    data = img.content
    return data if data.startswith(b"\xff\xd8\xff") and len(data) <= PHOTO_MAX_BYTES else None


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
def create_product(b: ProductIn, me: Person):
    return get_product(insert_product(b), me)


@app.get("/api/products/{pid}")
def product(pid: int, me: Person):
    return get_product(pid, me)


@app.put("/api/products/{pid}")
def update_product(pid: int, b: ProductIn, me: Person):
    """Changes the product; diary entries keep the values they were entered with."""
    get_product(pid)
    data = jpeg_of(b)
    with tx() as c:
        duplicate_ean(c, b.ean, pid)
        run(c, f"UPDATE products SET {','.join(k + '=?' for k in PRODUCT_COLUMNS)},portions=?,source=? WHERE id=?",
            *product_values(b), json.dumps([p.model_dump() for p in b.portions], ensure_ascii=False), b.source, pid)
        store_product_image(c, pid, data)
    return get_product(pid, me)


@app.delete("/api/products/{pid}")
def delete_product(pid: int):
    """Delete a product for everyone; diary entries keep their copied values (without the picture)."""
    with tx() as c:
        if not c.execute("DELETE FROM products WHERE id=?", (pid,)).rowcount:
            raise HTTPException(404, "Produkt nicht gefunden")
        run(c, "DELETE FROM favorites WHERE product_id=?", pid)
        run(c, "DELETE FROM searched WHERE product_id=?", pid)
        run(c, "UPDATE entries SET product_id=NULL, image=NULL WHERE product_id=?", pid)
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
    """entered: products this person entered in this slot, most recent first, with the amount of the last
    entry ("+" adds it again). searched: products last chosen from a search."""
    entered = q(
        "SELECT p.*, e.amount AS last_amount, e.unit AS last_unit, e.portion AS last_portion, max(e.day || ' ' || e.time) AS last "
        "FROM entries e JOIN products p ON p.id = e.product_id WHERE e.person_id=? AND e.slot=? AND e.deleted=0 "
        "GROUP BY p.id ORDER BY last DESC LIMIT ?", me["id"], slot, RECENT_SHOWN)
    searched = q("SELECT p.* FROM searched s JOIN products p ON p.id=s.product_id WHERE s.person_id=? ORDER BY s.at DESC",
                 me["id"])
    return {"entered": [product_out(p) for p in entered], "searched": [product_out(p) for p in searched]}


# --- Diary (decision 0038) ----------------------------------------------------------------------

class EntryIn(BaseModel):
    """A product amount (product_id, amount, unit, portion) or a quick entry (name and kcal, no product).
    slot None: from the time and the person's slot times."""
    day: date
    time: ClockTime
    slot: Slot | None = None
    product_id: int | None = None
    amount: float | None = Field(None, gt=0, le=100000)
    unit: Literal["g", "ml", "portion", "piece", "package"] = "g"
    portion: Text | None = None
    name: Text | None = None
    kcal: float | None = Field(None, ge=0, le=20000)
    protein: float | None = Field(None, ge=0, le=2000)
    carbs: float | None = Field(None, ge=0, le=2000)
    fat: float | None = Field(None, ge=0, le=2000)


ENTRY_COLUMNS = ("person_id", "day", "time", "slot", "product_id", "name", "brand", "image", "amount", "unit", "portion",
                 "grams", "basis", *products.NUTRIENTS)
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
    if b.product_id is None:
        if not b.name or b.kcal is None:
            raise HTTPException(400, "Ein Schnelleintrag braucht einen Namen und kcal.")
        totals = {k: getattr(b, k, None) for k in products.NUTRIENTS}
        return dict(person_id=me["id"], day=b.day.isoformat(), time=b.time, slot=slot, product_id=None, name=b.name,
                    brand=None, image=None, amount=None, unit=None, portion=None, grams=None, basis=None,
                    **{k: None if v is None else round(v, 1) for k, v in totals.items()})
    if b.amount is None:
        raise HTTPException(400, "Bitte eine Menge angeben.")
    if old and old["product_id"] == b.product_id and old["basis"]:
        basis, name, brand, image = json.loads(old["basis"]), old["name"], old["brand"], old["image"]
    else:
        p = get_product(b.product_id)
        basis, name, brand, image = {k: p[k] for k in BASIS_KEYS}, p["name"], p["brand"], p["image"]
    if basis.get("kcal") is None:
        raise HTTPException(400, f"Für „{name}“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")
    per_unit = products.unit_grams(basis, b.unit, b.portion)
    if not per_unit:
        raise HTTPException(400, "Für diese Einheit ist kein Gewicht bekannt.")
    grams = round(b.amount * per_unit, 1)
    return dict(person_id=me["id"], day=b.day.isoformat(), time=b.time, slot=slot, product_id=b.product_id, name=name,
                brand=brand, image=image, amount=b.amount, unit=b.unit, portion=b.portion if b.unit == "portion" else None,
                grams=grams, basis=json.dumps(basis, ensure_ascii=False), **products.values_of(basis, grams))


@app.put("/api/entries/{eid}")
def put_entry(eid: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{8,64}$")], b: EntryIn, me: Person):
    """Create or change an entry; the id is made by the app. Sending the same entry again changes nothing.
    A deleted entry comes back."""
    with tx() as c:
        if run(c, "SELECT 1 FROM entries WHERE id=? AND person_id<>?", eid, me["id"]):
            raise HTTPException(409, "Diese Eintrags-ID ist schon vergeben.")
        old = own_entry(c, me, eid)
        v = entry_values(b, me, old)
        now = datetime.now().isoformat(timespec="seconds")
        run(c, f"INSERT INTO entries(id,{','.join(ENTRY_COLUMNS)},deleted,updated) VALUES(?,{','.join('?' * len(ENTRY_COLUMNS))},0,?) "
               f"ON CONFLICT(id) DO UPDATE SET {','.join(f'{k}=excluded.{k}' for k in ENTRY_COLUMNS)},deleted=0,updated=excluded.updated",
            eid, *(v[k] for k in ENTRY_COLUMNS), now)
        return entry_out(own_entry(c, me, eid))


@app.delete("/api/entries/{eid}")
def delete_entry(eid: str, me: Person):
    """Marks the entry deleted (undo: bulk restore). Deleting twice is fine."""
    q("UPDATE entries SET deleted=1, updated=? WHERE id=? AND person_id=?", datetime.now().isoformat(timespec="seconds"), eid, me["id"])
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
    now = datetime.now().isoformat(timespec="seconds")
    with tx() as c:
        rows = {e["id"]: e for e in run(c, f"SELECT * FROM entries WHERE person_id=? AND id IN ({','.join('?' * len(b.ids))})",
                                        me["id"], *b.ids)}
        if b.action in ("delete", "restore"):
            for eid in rows:
                run(c, "UPDATE entries SET deleted=?, updated=? WHERE id=?", int(b.action == "delete"), now, eid)
            return {"changed": len(rows), "entries": []}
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
                copy = {**e, "day": b.day.isoformat(), "slot": b.slot or e["slot"]}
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


app.mount("/thumbs", StaticFiles(directory=THUMBS), name="thumbs")
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
