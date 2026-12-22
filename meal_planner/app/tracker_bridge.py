"""Products in the Ernährungstagebuch (decision 0042).

Once both add-ons are installed, the products live in the Ernährungstagebuch: the own ones move there
once (with their links), the product endpoints pass on to it, and the links point to its ids
(tracker_products). Reading photos stays here (the Essensplaner has the API key). Without it, or while
it isn't installed, the own products are used as before.
"""
import base64
import json
import logging
import os
import threading
import time
from datetime import date

import requests
from fastapi import HTTPException

from app import config, link, products, state
from app.db import q, run, tx
from app.product_store import PRODUCT_COLUMNS

MOVE_BATCH = 20  # products per call (with their pictures)
MOVE_RETRY = 600  # seconds after a failed move before it is tried again


def setting(key):
    rows = q("SELECT value FROM settings WHERE key=?", key)
    return rows[0]["value"] if rows else None


SOURCES = ("openfoodfacts", "photo", "manual", "estimate", "generic")


def checked_product(p):
    """A product as the Ernährungstagebuch sent it, checked like any outside input (review ARCH-4): texts
    cut to 200 characters, numbers out of range None, broken portions dropped. None without an id or name."""
    if not isinstance(p, dict) or type(p.get("id")) is not int or not products.text(p.get("name")):
        return None
    found = p.get("portions")
    portions = [{"name": products.text(x.get("name")), "grams": products.number(x.get("grams"), 10000)}
                for x in (found if isinstance(found, list) else []) if isinstance(x, dict)]
    return {**p, "ean": products.text(p.get("ean"), 14) or None, "name": products.text(p.get("name")),
            "brand": products.text(p.get("brand")) or None, "quantity": products.text(p.get("quantity")) or None,
            "package_grams": products.number(p.get("package_grams"), 100000) or None,
            "piece_grams": products.number(p.get("piece_grams"), 100000) or None,
            "portions": [x for x in portions if x["name"] and x["grams"]][:10],
            "source": p.get("source") if p.get("source") in SOURCES else "manual",
            "image": products.text(p.get("image"), 500) or None, **products.nutrients_of(p)}


def tracker_product(p):
    """A product of the Ernährungstagebuch, checked, its picture through this add-on (the browser reaches
    only this one). 502 if it is unusable."""
    if not (p := checked_product(p)):
        raise HTTPException(502, "Das Ernährungstagebuch hat ein unbrauchbares Produkt geschickt.")
    image = p["image"] or ""
    return {**p, "image": "tracker/" + image if image.startswith("thumbs/") else p["image"]}


def tracker_product_list(found):
    """The usable products of a list from the Ernährungstagebuch (the others are left out and logged)."""
    good = [tracker_product(p) for p in (found if isinstance(found, list) else []) if checked_product(p)]
    if len(good) != (len(found) if isinstance(found, list) else 1):
        logging.getLogger("meal_planner.link").warning("unusable products of the Ernährungstagebuch left out")
    return good


class TrackerProducts:
    """The Ernährungstagebuch's products by id, for recipe nutrition; asked again after TTL seconds or a change.
    If it doesn't answer, the last list is used (empty before the first). One caller asks; the others get
    the last list meanwhile instead of waiting for the HTTP call (review MP-5)."""
    TTL = 30

    def __init__(self):
        self.lock = threading.Lock()  # guards the fields below; never held during a request
        self.asking = threading.Lock()
        self.items, self.at, self.loaded, self.version = {}, None, False, 0

    def fresh(self):
        return self.at is not None and time.monotonic() - self.at <= self.TTL

    def get(self):
        with self.lock:
            if self.fresh():
                return self.items
            wait, version = not self.loaded, self.version
        if not self.asking.acquire(blocking=wait):
            return self.items
        try:
            with self.lock:
                if self.fresh():  # loaded while this call waited
                    return self.items
                version = self.version
            try:
                r = state.TRACKER.call("GET", "/api/link/products")
                r.raise_for_status()
                items = {p["id"]: p for p in tracker_product_list(r.json())}
            except (link.Unavailable, requests.RequestException, ValueError) as e:
                logging.getLogger("meal_planner.link").warning("products of the Ernährungstagebuch: %s", e)
                items = None
            with self.lock:
                if items is not None:
                    self.items = items
                self.loaded = True
                if self.version == version:  # a change during the call: ask again next time
                    self.at = time.monotonic()
                return self.items
        finally:
            self.asking.release()

    def changed(self):
        with self.lock:
            self.at = None
            self.version += 1


state.tracker_products = TrackerProducts()


def move_products():
    """Moves the own products to the Ernährungstagebuch, once: same EAN (or name and brand) there means the
    one there is used. The links go along; the own products and their links stay as they were."""
    with state.move_lock:
        if setting("products_moved"):
            return
        own = q("SELECT * FROM products ORDER BY id")
        ids = {}
        for start in range(0, len(own), MOVE_BATCH):
            body = []
            for p in own[start:start + MOVE_BATCH]:
                path, photo = f"{config.THUMBS}/p{p['id']}.jpg", None
                if p["image"] and os.path.isfile(path):
                    with open(path, "rb") as f:
                        photo = base64.b64encode(f.read()).decode()
                body.append({**{k: p[k] for k in PRODUCT_COLUMNS}, "portions": json.loads(p["portions"] or "[]"),
                             "source": p["source"] or "manual", "ref": p["id"], "photo": photo})
            r = state.TRACKER.call("POST", "/api/link/products/import", json={"products": body}, timeout=60)
            r.raise_for_status()
            ids |= r.json()["ids"]
        with tx() as c:
            for row in run(c, "SELECT * FROM ingredient_products"):
                if str(row["product_id"]) in ids:
                    run(c, "INSERT OR REPLACE INTO tracker_products(key,name,product_id) VALUES(?,?,?)",
                        row["key"], row["name"], ids[str(row["product_id"])])
            run(c, "INSERT OR REPLACE INTO settings(key,value) VALUES('products_moved',?)", date.today().isoformat())
        state.tracker_products.changed()
        logging.getLogger("meal_planner.link").info("%d products moved to the Ernährungstagebuch", len(own))


def in_tracker(move=True):
    """True if the products live in the Ernährungstagebuch: it is installed and running, and the own
    products moved there (with move: now, the first time). Read paths (recipes, the facts poll, sensors)
    pass move=False: the move uploads pictures and must not hold them up (review MP-5); it runs at startup
    (move_at_startup) and from the product endpoints."""
    if not state.TRACKER.available():
        return False
    if setting("products_moved"):
        return True
    if not move:
        return False
    if state.move_failed["at"] and time.monotonic() - state.move_failed["at"] < MOVE_RETRY:
        return False
    try:
        move_products()
        return True
    except (link.Unavailable, requests.RequestException, ValueError, KeyError) as e:
        logging.getLogger("meal_planner.link").warning("moving the products to the Ernährungstagebuch failed: %s", e)
        state.move_failed["at"] = time.monotonic()
        return False


def move_at_startup(delay=30):
    """Thread target (main.lifespan): the move once the Ernährungstagebuch had time to start too."""
    time.sleep(delay)
    try:
        in_tracker()
    except Exception:  # never let the thread die loudly; the product endpoints try again
        logging.getLogger("meal_planner.link").exception("moving the products at startup")


def tracker_json(method, path, request=None, **kwargs):
    """A call to the Ernährungstagebuch; its errors (German) are passed on."""
    try:
        r = state.TRACKER.call(method, path, request=request, **kwargs)
    except link.Unavailable:
        raise HTTPException(424, "Das Ernährungstagebuch ist gerade nicht erreichbar.") from None
    if not r.ok:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = None
        raise HTTPException(r.status_code, detail or "Das Ernährungstagebuch hat die Anfrage abgelehnt.")
    try:
        return r.json()
    except ValueError:
        raise HTTPException(502, "Das Ernährungstagebuch hat unlesbar geantwortet.") from None
