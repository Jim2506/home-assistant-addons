"""Products as both add-ons store them: the request model, the stored columns, pictures (own photo or one
from Open Food Facts) and writing a product row (decisions 0034, 0037, 0044).

The same file in both add-ons: tests/test_shared.py fails when the copies differ (decisions 0049, 0084).
"""
import base64
import json
import logging
import os
import tempfile
import threading
import time
from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlparse

import requests
from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints, field_validator

from app import config
from app.db import on_rollback, run, tx
from app.off import NUTRIENTS, USER_AGENT, deadline, valid_ean, within

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Per100 = Annotated[float, Field(ge=0, le=100)]

PRODUCT_COLUMNS = ("ean", "name", "brand", "quantity", "package_grams", "piece_grams", *NUTRIENTS)
IMAGE_HOSTS = ("openfoodfacts.org", "openfoodfacts.net")  # pictures are only downloaded from there
# How long saving a new product waits for its picture from Open Food Facts; a later one is added afterwards (0106).
PICTURE_WAIT = 1.5
log = logging.getLogger("products")


# --- The request model (the wire format of the shared product-form.js) ---------------------------

class PortionIn(BaseModel):
    name: RequiredText
    grams: float = Field(gt=0, le=10000)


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
    # estimate, generic: the Ernährungstagebuch's own sources, also edited in the Essensplaner (decision 0079)
    source: Literal["openfoodfacts", "photo", "manual", "estimate", "generic"] = "manual"
    image_url: str | None = None
    photo: Annotated[str, StringConstraints(max_length=8_000_000)] | None = None

    @field_validator("ean")
    @classmethod
    def check_ean(cls, v):
        v = "".join((v or "").split()) or None
        if v and not valid_ean(v):
            raise ValueError("invalid EAN")
        return v

    @field_validator("brand", "quantity")
    @classmethod
    def empty_is_none(cls, v):
        return v or None


# --- Pictures ------------------------------------------------------------------------------------

def photo_bytes(photo):
    """An own photo (base64 JPEG) as bytes; German errors for anything else or too big."""
    try:
        data = base64.b64decode(photo, validate=True)
    except ValueError:
        raise HTTPException(415, "Das Foto muss ein JPEG-Bild sein.") from None
    if not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(415, "Das Foto muss ein JPEG-Bild sein.")
    if len(data) > config.PHOTO_MAX_BYTES:
        raise HTTPException(413, "Das Foto ist zu groß (höchstens 5 MB).")
    return data


def jpeg_of(b: ProductIn):
    """The picture to store: the own photo, else the downloaded image_url; None if there is none (or it fails)."""
    if b.photo:
        return photo_bytes(b.photo)
    return off_image(b.image_url)


def off_image(image_url, until=None):
    """A product picture from Open Food Facts: only from its hosts, no redirects, at most 5 MB, JPEG
    (decision 0044). until: the deadline of the work it belongs to (off.deadline(); default: its own). None if it
    can't be had by then; the product is then saved without picture (BUG-078)."""
    url = urlparse(image_url or "")
    host = (url.hostname or "").lower()
    if url.scheme != "https" or not any(host == h or host.endswith("." + h) for h in IMAGE_HOSTS):
        return None
    until = deadline() if until is None else until
    if time.monotonic() >= until:
        return None
    try:
        return within(until, lambda: download_jpeg(image_url, until))
    except (requests.RequestException, TimeoutError):
        return None


def download_jpeg(image_url, until):
    data = bytearray()
    with requests.get(image_url, timeout=20, headers={"User-Agent": USER_AGENT},
                      allow_redirects=False, stream=True) as img:
        if img.status_code != 200:
            return None
        for chunk in img.iter_content(1024):  # small: a slow download, too, soon notices that nobody waits any more
            data += chunk
            if len(data) > config.PHOTO_MAX_BYTES or time.monotonic() >= until:
                return None
    return bytes(data) if data.startswith(b"\xff\xd8\xff") else None


_pictures = threading.Condition()  # guards the two below
_loading = set()  # the downloads under way
_awaited = {}  # product id -> the download whose picture it gets


def load_picture(pid, image_url, until=None, stored=None):
    """Downloads a new product's picture and stores it, in the background: waits for it at most PICTURE_WAIT, and one
    that comes later (until: see off_image) is added then, if the product is still there without a picture (decision
    0106). stored(c, pid): called in the transaction that stored it."""
    if not image_url:
        return
    until = deadline() if until is None else until
    download = object()
    with _pictures:
        _loading.add(download)
        _awaited[pid] = download

    def work():
        try:
            if data := off_image(image_url, until):
                with tx(immediate=True) as c:
                    if _awaited.get(pid) is download and run(c, "SELECT 1 FROM products WHERE id=? AND image IS NULL", pid):
                        store_product_image(c, pid, data)
                        if stored:
                            stored(c, pid)
        except Exception:  # e.g. the database is busy: the product stays without picture, as after a failed download
            log.exception("The picture of product %s could not be stored", pid)
        finally:
            with _pictures:
                _loading.discard(download)
                if _awaited.get(pid) is download:
                    del _awaited[pid]
                _pictures.notify_all()
    threading.Thread(target=work, daemon=True).start()
    with _pictures:
        _pictures.wait_for(lambda: download not in _loading, PICTURE_WAIT)


def wait_for_pictures(timeout):
    """Waits at most timeout seconds until no picture is under way any more; False if one still is (tests)."""
    with _pictures:
        return _pictures.wait_for(lambda: not _loading, timeout)


def store_product_image(c, pid, data):
    if data:
        write_picture(f"{config.THUMBS}/p{pid}.jpg", data)
        run(c, "UPDATE products SET image=? WHERE id=?", f"thumbs/p{pid}.jpg?v={time.time_ns() // 1_000_000}", pid)


def write_picture(path, data):
    """Writes a picture whole or not at all: a temp file, then os.replace (review BE-5). A new file written in a
    transaction is removed again if it rolls back, so no picture stays behind without its row."""
    new = not os.path.exists(path)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        remove_file(tmp)
        raise
    if new:
        on_rollback(lambda: remove_file(path))


def remove_file(path):
    try:
        os.remove(path)
    except OSError:
        pass


# --- Rows ----------------------------------------------------------------------------------------

def product_values(b: ProductIn):
    v = b.model_dump()
    return [round(v[k], 1) if isinstance(v[k], float) else v[k] for k in PRODUCT_COLUMNS]


def portions_json(b: ProductIn):
    return json.dumps([p.model_dump() for p in b.portions], ensure_ascii=False)


def duplicate_ean(c, ean, pid=None):
    if ean and (dup := run(c, "SELECT id, name FROM products WHERE ean=? AND id IS NOT ?", ean, pid)):
        raise HTTPException(409, f"Dieses Produkt ist schon gespeichert: „{dup[0]['name']}“.")


def same_product(c, b: ProductIn):
    """The id of the product already here with the same EAN, or without EAN the same name and brand; else None."""
    same = (run(c, "SELECT id FROM products WHERE ean=?", b.ean) if b.ean else
            run(c, "SELECT id FROM products WHERE ean IS NULL AND name=? COLLATE NOCASE AND coalesce(brand,'')=? COLLATE NOCASE",
                b.name, b.brand or ""))
    return same[0]["id"] if same else None


def insert_product_row(c, b: ProductIn):
    """A new product row (no EAN check, no picture) → its id."""
    pid = run(c, f"INSERT INTO products({','.join(PRODUCT_COLUMNS)},portions,source,created) "
                 f"VALUES({','.join('?' * (len(PRODUCT_COLUMNS) + 3))})", *product_values(b), portions_json(b),
              b.source, date.today().isoformat())
    with _pictures:  # the Essensplaner gives a deleted product's id again: its picture isn't this one's (BUG-221)
        _awaited.pop(pid, None)
    return pid


def write_product(c, b: ProductIn, picture, pid=None):
    """Saves b as a new product (pid None) or over product pid, refusing an EAN another product has, and
    stores its picture (bytes from jpeg_of, fetched before the transaction; None keeps the old one) → the id."""
    duplicate_ean(c, b.ean, pid)
    if pid is None:
        pid = insert_product_row(c, b)
    else:
        run(c, f"UPDATE products SET {','.join(k + '=?' for k in PRODUCT_COLUMNS)},portions=?,source=? WHERE id=?",
            *product_values(b), portions_json(b), b.source, pid)
    store_product_image(c, pid, picture)
    return pid


def save_new_product(b: ProductIn, until=None, stored=None, or_same=False):
    """Saves b as a new product, refusing an EAN another one has, or with or_same giving that one → the id. An own
    photo is stored with it; for one from Open Food Facts, until and stored: see load_picture."""
    photo = photo_bytes(b.photo) if b.photo else None
    with tx(immediate=True) as c:  # checked, then written: someone else may save it right now (BUG-070, BUG-092)
        if or_same and (pid := same_product(c, b)) is not None:
            return pid
        pid = write_product(c, b, photo)
    if not photo:
        load_picture(pid, b.image_url, until, stored)
    return pid
