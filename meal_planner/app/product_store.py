"""The add-on's own products (decision 0034): stored values, pictures, links to ingredient names."""
import base64
import json
import time
from urllib.parse import urlparse

import requests
from fastapi import HTTPException

from app import config, products
from app.db import q, run
from app.models import ProductIn

PRODUCT_COLUMNS = ("ean", "name", "brand", "quantity", "package_grams", "piece_grams", *products.NUTRIENTS)
IMAGE_HOSTS = ("openfoodfacts.org", "openfoodfacts.net")  # pictures are only downloaded from there


def product_out(p):
    p = dict(p)
    p["portions"] = json.loads(p.get("portions") or "[]")
    return p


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
        if len(data) > config.PHOTO_MAX_BYTES:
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


def local_products():
    """The own products by name, each with the ingredient names it is linked to."""
    links = {}
    for row in q("SELECT name, product_id FROM ingredient_products ORDER BY name"):
        links.setdefault(row["product_id"], []).append(row["name"])
    return [{**product_out(p), "ingredients": links.get(p["id"], [])}
            for p in q("SELECT * FROM products ORDER BY name COLLATE NOCASE, brand COLLATE NOCASE")]
