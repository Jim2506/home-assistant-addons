"""Products in the Ernährungstagebuch (decision 0042).

Once both add-ons are installed, the products live in the Ernährungstagebuch: the own ones move there
once (with their links), the product endpoints pass on to it, and the links point to its ids
(tracker_products). Reading photos stays here (the Essensplaner has the API key). While it is stopped the own
products can be looked at, but not changed (products_in_tracker); without it installed they are the ones in use,
and move again if it comes back (decision 0105).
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
from app.product_data import PRODUCT_COLUMNS

MOVE_BATCH = 20  # products per call (with their pictures)
MOVE_RETRY = 600  # seconds after a failed move before it is tried again
STOPPED = ("Das Ernährungstagebuch läuft nicht oder ist nicht erreichbar. Die Produkte liegen dort: starte es und versuche es "
           "dann noch einmal.")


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
                r = state.tracker.call("GET", "/api/link/products")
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


def photo_of(p):
    """base64 of an own product's picture, or None."""
    path = f"{config.THUMBS}/p{p['id']}.jpg"
    if not p["image"] or not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def import_products(own):
    """Sends own products to the Ernährungstagebuch → {own id: id there}. Same EAN (or name and brand) there means
    the one there is used."""
    ids = {}
    for start in range(0, len(own), MOVE_BATCH):
        body = [{**{k: p[k] for k in PRODUCT_COLUMNS}, "portions": json.loads(p["portions"] or "[]"),
                 "source": p["source"] or "manual", "ref": p["id"], "photo": photo_of(p)} for p in own[start:start + MOVE_BATCH]]
        r = state.tracker.call("POST", "/api/link/products/import", json={"products": body}, timeout=60)
        r.raise_for_status()
        ids |= {int(own_id): there for own_id, there in r.json()["ids"].items()}
    return ids


def update_there(p, was, there):
    """Saves what was changed in an own product (was: before) in the same product of the Ernährungstagebuch, whose
    other values stay → its id, or None if there is none (any more) or it can't have the new EAN."""
    def same(x):
        if was["ean"]:
            return x["ean"] == was["ean"]
        return not x["ean"] and all((x[k] or "").casefold() == (was[k] or "").casefold() for k in ("name", "brand"))

    if not (found := next(filter(same, there), None)):
        return None
    body = {k: p[k] if p[k] != was.get(k, p[k]) else found[k] for k in (*PRODUCT_COLUMNS, "source")}
    body["portions"] = json.loads(p["portions"] or "[]") if p["portions"] != was["portions"] else found["portions"]
    if p["image"] != was["image"]:
        body["photo"] = photo_of(p)
    r = state.tracker.call("PUT", f"/api/link/products/{found['id']}", json=body, timeout=60)
    if r.status_code in (404, 409):
        return None
    r.raise_for_status()
    return found["id"]


def move_changes(gone, own, links, there):
    """The Ernährungstagebuch is back with its old data: only what was added or changed here since it was gone goes
    there → ({own id: id there}, {ingredient key: its own link, None if it was removed})."""
    changed = {key: links.get(key) for key in links.keys() | gone["links"].keys()
               if (links[key]["product_id"] if key in links else None) != gone["links"].get(key)}
    loose = {r["key"] for r in q("SELECT key FROM loose_ingredients")}
    changed |= dict.fromkeys(loose - set(gone["loose"]) - links.keys())  # "Kein Produkt nötig" since
    there = [p for p in map(checked_product, there) if p]
    at = {p["id"] for p in there}
    settled = loose | changed.keys() | {r["key"] for r in q("SELECT key, product_id FROM tracker_products") if r["product_id"] in at}
    ids, add = {}, []
    for p in own:
        was = gone["products"].get(str(p["id"]))
        if was is None:
            add.append(p)
        elif any(p[k] != v for k, v in was.items()):  # not a column an update of the add-on brought
            if found := update_there(p, was, there):
                ids[p["id"]] = found
            else:  # deleted there: added again, with its ingredients that have nothing else there
                add.append(p)
                changed |= {key: link for key, link in links.items() if link["product_id"] == p["id"] and key not in settled}
    chosen = {link["product_id"] for link in changed.values() if link}
    add += [p for p in own if p["id"] in chosen and p["id"] not in ids and p not in add]
    return ids | import_products(add), changed


def move_products():
    """Moves the own products to the Ernährungstagebuch, once, with their links (import_products); here they stay as
    they were. Again after it was uninstalled (own_products_again): a new one is empty and gets everything, and the
    links to the old one's ids go. One with products from before that day has its old data (a backup of Home
    Assistant): it gets only what was changed here since (move_changes)."""
    with state.move_lock:
        if setting("products_moved"):
            return
        gone = json.loads(setting("tracker_gone") or "null")
        own = q("SELECT * FROM products ORDER BY id")
        links = {row["key"]: row for row in q("SELECT * FROM ingredient_products")}
        there = []
        if gone:
            r = state.tracker.call("GET", "/api/link/products")
            r.raise_for_status()
            if not isinstance(there := r.json(), list):
                raise ValueError("no list of products")
        old_data = any(isinstance(p, dict) and isinstance(p.get("created"), str) and p["created"] < gone["day"] for p in there)
        ids, links = move_changes(gone, own, links, there) if old_data else (import_products(own), links)
        with tx() as c:
            if gone and not old_data:
                run(c, "DELETE FROM tracker_products")
            for key, row in links.items():
                if row is None:
                    run(c, "DELETE FROM tracker_products WHERE key=?", key)
                elif row["product_id"] in ids:
                    run(c, "INSERT OR REPLACE INTO tracker_products(key,name,product_id) VALUES(?,?,?)",
                        key, row["name"], ids[row["product_id"]])
            run(c, "DELETE FROM settings WHERE key='tracker_gone'")
            run(c, "INSERT OR REPLACE INTO settings(key,value) VALUES('products_moved',?)", date.today().isoformat())
            run(c, "INSERT INTO settings(key,value) VALUES('moves','1') ON CONFLICT(key) DO UPDATE SET value=value+1")
        state.tracker_products.changed()
        logging.getLogger("meal_planner.link").info("%d products moved to the Ernährungstagebuch", len(ids))


def own_products_again():
    """The Ernährungstagebuch is clearly not installed any more: the own products are the ones in use, and move
    again if it comes back (decision 0105). tracker_gone keeps the day and the own products and links as they are
    now, to tell then what was changed meanwhile."""
    if not setting("products_moved"):
        return
    with tx(immediate=True) as c:
        gone = {"day": date.today().isoformat(), "products": {p["id"]: p for p in run(c, "SELECT * FROM products")},
                "links": {row["key"]: row["product_id"] for row in run(c, "SELECT * FROM ingredient_products")},
                "loose": [row["key"] for row in run(c, "SELECT key FROM loose_ingredients")]}
        run(c, "DELETE FROM settings WHERE key='products_moved'")
        run(c, "INSERT OR REPLACE INTO settings(key,value) VALUES('tracker_gone',?)", json.dumps(gone, ensure_ascii=False))


def own_product_deleted(c, pid):
    """While the Ernährungstagebuch is gone: a new own product may get this id again, and is no change of the old one
    then; its ingredients count as unlinked."""
    if gone := json.loads(setting("tracker_gone") or "null"):
        gone["products"].pop(str(pid), None)
        gone["links"] = {key: 0 if linked == pid else linked for key, linked in gone["links"].items()}
        run(c, "UPDATE settings SET value=? WHERE key='tracker_gone'", json.dumps(gone, ensure_ascii=False))


def own_link_carried(c, old_key, new_key):
    """While the Ernährungstagebuch is gone: an own link was copied to a renamed ingredient. Unless it was chosen
    meanwhile, that is no change: the link there was copied too."""
    if gone := json.loads(setting("tracker_gone") or "null"):
        [link] = run(c, "SELECT product_id FROM ingredient_products WHERE key=?", old_key)
        if gone["links"].get(old_key) == link["product_id"]:
            gone["links"][new_key] = link["product_id"]
            run(c, "UPDATE settings SET value=? WHERE key='tracker_gone'", json.dumps(gone, ensure_ascii=False))


def in_tracker(move=True):
    """True if the products live in the Ernährungstagebuch: it is installed and running, and the own
    products moved there (with move: now, the first time). Read paths (recipes, the facts poll, sensors)
    pass move=False: the move uploads pictures and must not hold them up (review MP-5); it runs at startup
    (move_at_startup) and from the product endpoints."""
    if not state.tracker.available():
        if move and state.tracker.not_installed:  # the last answer; the Supervisor isn't asked again
            own_products_again()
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


def products_in_tracker(refusal=STOPPED):
    """For what changes, backs up or restores products: True if they live in the Ernährungstagebuch, False if the own
    ones are in use (before the move, or without it installed). 424 with this refusal if they live there but it is
    stopped or can't be reached: the own ones are those of the day of the move, and no one reads them once it runs
    again (decisions 0104, 0105)."""
    if in_tracker():
        return True
    if not setting("products_moved"):
        return False
    if state.tracker.absent():
        own_products_again()
        return False
    if in_tracker():  # started meanwhile: absent() asked the Supervisor again
        return True
    raise HTTPException(424, refusal)


def product_store(tracker):
    """Where a product with its id is from, as the app gets it and sends it back with the id: the same id is another
    product in the Ernährungstagebuch, and in one installed later."""
    return f"tracker{setting('moves') or ''}" if tracker else "own"


def check_store(store, tracker):
    """409 if the app's product is from elsewhere than the products in use now (decision 0105). None: an app from
    before that, still kept on a phone."""
    if store and store != product_store(tracker):
        where = "aus dem Ernährungstagebuch" if tracker else "aus dem Essensplaner, weil das Ernährungstagebuch nicht läuft"
        raise HTTPException(409, f"Die Produkte kommen jetzt {where}. Es wurde nichts geändert: öffne das Produkt bitte noch einmal.")


def products_wait():
    """Whether products can't be changed because the Ernährungstagebuch they live in is stopped, for a notice: from
    the last answer, without asking the Supervisor."""
    return not state.tracker.available() and not state.tracker.not_installed and bool(setting("products_moved"))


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
        r = state.tracker.call(method, path, request=request, **kwargs)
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
