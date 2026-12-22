"""The shared products as stored here: reading, saving and their pictures (Open Food Facts lookups and
EAN checks are in products.py / off.py)."""
import base64
import json
import os
import time
from datetime import date
from urllib.parse import urlparse

import requests
from fastapi import HTTPException

from app import config, products
from app.db import q, run, tx
from app.models import ProductIn

PRODUCT_COLUMNS = ("ean", "name", "brand", "quantity", "package_grams", "piece_grams", *products.NUTRIENTS)
# General foods without a barcode (decision 0079): values per 100 g from the Bundeslebensmittelschlüssel 4.0 (Max
# Rubner-Institut, CC BY 4.0; bls_code per food), names with their other names after "/", the weight of a piece
# or a portion.
FOODS = os.path.join(os.path.dirname(__file__), "foods.json")
IMAGE_HOSTS = ("openfoodfacts.org", "openfoodfacts.net")  # pictures are only downloaded from there


# --- Search by name: the own products (routes/products.py) and the Bundeslebensmittelschlüssel (bls.py) ---
PLURAL_ENDS = ("en", "n", "e", "s")  # "Tomaten" finds "Tomate", "Möhren" "Möhre/Karotte" (decision 0079)


def word_forms(word):
    """A search word and, for a German plural, the word without its ending (at least 4 letters stay)."""
    return [word, *(word[:-len(end)] for end in PLURAL_ENDS if word.endswith(end) and len(word) - len(end) >= 4)]


def word_in(word, text):
    return any(form in text for form in word_forms(word))


def name_rank(name, word):
    """0: the name, or one of its other names after "/" ("Möhre/Karotte"), is the word; 1: the name starts with
    it; 2: another name does; 3: the word is somewhere else."""
    parts, forms = [p.strip() for p in name.casefold().split("/")], word_forms(word)
    if any(p in forms for p in parts):
        return 0
    if any(parts[0].startswith(f) for f in forms):
        return 1
    return 2 if any(p.startswith(f) for p in parts[1:] for f in forms) else 3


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
                if len(data) > config.PHOTO_MAX_BYTES:
                    return None
    except requests.RequestException:
        return None
    return bytes(data) if data.startswith(b"\xff\xd8\xff") else None


def store_product_image(c, pid, data):
    if data:
        with open(f"{config.THUMBS}/p{pid}.jpg", "wb") as f:
            f.write(data)
        run(c, "UPDATE products SET image=? WHERE id=?", f"thumbs/p{pid}.jpg?v={time.time_ns() // 1_000_000}", pid)


def duplicate_ean(c, ean, pid=None):
    if ean and (dup := run(c, "SELECT id, name FROM products WHERE ean=? AND id IS NOT ?", ean, pid)):
        raise HTTPException(409, f"Dieses Produkt ist schon gespeichert: „{dup[0]['name']}“.")


def same_product(b: ProductIn):
    """The id of the product already here with the same EAN, or without EAN the same name and brand; else None."""
    same = (q("SELECT id FROM products WHERE ean=?", b.ean) if b.ean else
            q("SELECT id FROM products WHERE ean IS NULL AND name=? COLLATE NOCASE AND coalesce(brand,'')=? COLLATE NOCASE",
              b.name, b.brand or ""))
    return same[0]["id"] if same else None


def product_here(b: ProductIn):
    """(id, new): the same product already here, or this one added; a broken picture is left off."""
    if (pid := same_product(b)) is not None:
        return pid, False
    b = b.model_copy(update={"image_url": None})
    try:
        return insert_product(b), True
    except HTTPException:
        return insert_product(b.model_copy(update={"photo": None})), True


def seed_foods(c):
    """Adds the general foods as products (source "generic") that are not here yet: a product without EAN of
    the same name stays as it is. Returns how many were added."""
    with open(FOODS, encoding="utf-8") as f:
        foods = json.load(f)
    have = {r["name"].casefold() for r in run(c, "SELECT name FROM products WHERE ean IS NULL")}
    added = 0
    for food in foods:
        if food["name"].casefold() in have:
            continue
        run(c, f"INSERT INTO products(name,piece_grams,{','.join(products.NUTRIENTS)},portions,source,created) "
               f"VALUES({','.join('?' * (len(products.NUTRIENTS) + 5))})",
            food["name"], food["piece_grams"], *(food[k] for k in products.NUTRIENTS),
            json.dumps(food["portions"], ensure_ascii=False), "generic", date.today().isoformat())
        added += 1
    return added


def insert_product(b: ProductIn):
    data = jpeg_of(b)
    with tx() as c:
        duplicate_ean(c, b.ean)
        pid = run(c, f"INSERT INTO products({','.join(PRODUCT_COLUMNS)},portions,source,created) "
                     f"VALUES({','.join('?' * (len(PRODUCT_COLUMNS) + 3))})", *product_values(b),
                  json.dumps([p.model_dump() for p in b.portions], ensure_ascii=False), b.source, date.today().isoformat())
        store_product_image(c, pid, data)
    return pid
