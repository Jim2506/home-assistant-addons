"""Products (decision 0034): the own ones, or the Ernährungstagebuch's once they live there (decision 0042). While it is
stopped then, they can be looked at, and every change is refused (products_in_tracker, decision 0105)."""
import os

from fastapi import APIRouter, HTTPException, Request

from app import claude, config, importer, products, state
from app.db import q, run, tx
from app.models import BarcodePhotoIn, LooseIn, ProductLinkIn, ProductPhotosIn
from app.off import OFF_DEADLINE_S
from app.product_data import ProductIn, jpeg_of, write_product
from app.product_store import local_products, product_out
from app.routes.imports import claude_action
from app.tracker_bridge import (check_store, in_tracker, own_product_deleted, product_store, products_in_tracker, tracker_json,
                                tracker_product, tracker_product_list)
from app.names import name_key
from app.recipes import ingredient_list

router = APIRouter()

# For the tracker's answers that may wait for Open Food Facts: longer than its deadline and the 15 s its database may
# be busy after that (db.py), else a product it saves is reported as not saved (BUG-107); shorter than the app's wait
# (LOOKUP_MS in product-form.js; BUG-078).
TRACKER_OFF_S = OFF_DEADLINE_S + 17


def with_links(p, tracker):
    table = "tracker_products" if tracker else "ingredient_products"
    p["ingredients"] = [r["name"] for r in q(f"SELECT name FROM {table} WHERE product_id=? ORDER BY name", p["id"])]
    p["store"] = product_store(tracker)
    return p


def own_product(pid):
    rows = q("SELECT * FROM products WHERE id=?", pid)
    if not rows:
        raise HTTPException(404, "Produkt nicht gefunden")
    return with_links(product_out(rows[0]), False)


@router.get("/api/products")
def list_products(request: Request):
    """The products by name, each with the ingredient names it is linked to (the Ernährungstagebuch's,
    once they live there)."""
    if not in_tracker():
        return local_products()
    links, store = {}, product_store(True)
    for row in q("SELECT name, product_id FROM tracker_products ORDER BY name"):
        links.setdefault(row["product_id"], []).append(row["name"])
    return [{**p, "ingredients": links.get(p["id"], []), "store": store}
            for p in tracker_product_list(tracker_json("GET", "/api/link/products", request))]


@router.get("/api/products/lookup")
def lookup_product(ean: str, request: Request):
    """A scanned EAN: the own product ({product}), else a draft from Open Food Facts ({draft}), else 404."""
    ean = "".join(ean.split())
    if not products.valid_ean(ean):
        raise HTTPException(400, "Ungültige EAN-Nummer. Bitte die Ziffern unter dem Strichcode prüfen.")
    if in_tracker():
        found = tracker_json("GET", "/api/link/products/lookup", request, params={"ean": ean}, timeout=TRACKER_OFF_S)
        if not isinstance(found, dict) or not ("product" in found or isinstance(found.get("draft"), dict)):
            raise HTTPException(502, "Das Ernährungstagebuch hat unlesbar geantwortet.")
        if "product" in found:
            found["product"] = with_links(tracker_product(found["product"]), True)
        return found
    if own := q("SELECT id FROM products WHERE ean=?", ean):
        return {"product": own_product(own[0]["id"])}
    products_in_tracker()  # refuses a new product that couldn't be saved, before the search
    try:
        draft = products.lookup_off(ean)
    except products.Busy as e:
        raise HTTPException(429, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    if not draft:
        raise HTTPException(404, "Produkt nicht gefunden")
    return {"draft": draft}


@router.post("/api/products/read")
def read_product_photos(b: ProductPhotosIn, request: Request):
    """Photos of the front and the nutrition table -> a draft (not saved); takes a few seconds."""
    products_in_tracker()  # refused before the paid call if the product couldn't be saved
    claude_action(request)
    try:
        d = importer.read_product(b.images)
    except Exception as e:
        raise HTTPException(502, f"Die Fotos konnten nicht gelesen werden: {claude.error_text(e)}") from e
    if not (draft := products.photo_draft(d)):
        raise HTTPException(422, "Auf den Fotos ist kein Produkt zu erkennen.")
    return {"draft": draft}


@router.post("/api/products/barcode")
def read_barcode_photo(b: BarcodePhotoIn, request: Request):
    """Digits of a barcode on a photo, for phones whose browser can't decode barcodes itself."""
    products_in_tracker()  # as for the other photos
    claude_action(request)
    try:
        code = importer.read_barcode(b.image)
    except Exception as e:
        raise HTTPException(502, f"Das Foto konnte nicht gelesen werden: {claude.error_text(e)}") from e
    if not code or not products.valid_ean(code):
        raise HTTPException(422, "Kein Strichcode zu erkennen. Bitte die Nummer eintippen.")
    return {"ean": code}


@router.post("/api/products")
def create_product(b: ProductIn, request: Request):
    if products_in_tracker():
        made = tracker_json("POST", "/api/link/products", request, json=b.model_dump(), timeout=TRACKER_OFF_S)
        state.tracker_products.changed()
        return with_links(tracker_product(made), True)
    data = jpeg_of(b)
    with tx(immediate=True) as c:  # the EAN is checked, then written: someone else may save it right now (BUG-092)
        pid = write_product(c, b, data)
    return own_product(pid)


@router.get("/api/products/{pid}")
def product(pid: int, request: Request, store: str | None = None):
    """store, here and below: the product's, as the app got it with the id; 409 if the products are elsewhere now."""
    check_store(store, tracker := in_tracker())
    if tracker:
        return with_links(tracker_product(tracker_json("GET", f"/api/link/products/{pid}", request)), True)
    return own_product(pid)


@router.put("/api/products/{pid}")
def update_product(pid: int, b: ProductIn, request: Request, store: str | None = None):
    check_store(store, tracker := products_in_tracker())
    if tracker:
        changed = tracker_json("PUT", f"/api/link/products/{pid}", request, json=b.model_dump(), timeout=TRACKER_OFF_S)
        state.tracker_products.changed()
        return with_links(tracker_product(changed), True)
    own_product(pid)
    data = jpeg_of(b)
    with tx(immediate=True) as c:  # the EAN is checked, then written: someone else may save it right now (BUG-092)
        if not run(c, "SELECT 1 FROM products WHERE id=?", pid):  # deleted while the picture loaded (BUG-144)
            raise HTTPException(404, "Produkt nicht gefunden")
        write_product(c, b, data, pid)
    return own_product(pid)


@router.delete("/api/products/{pid}")
def delete_product(pid: int, request: Request, store: str | None = None):
    """Delete a product; ingredients linked to it go back to the generic values. In the Ernährungstagebuch
    it is deleted for everyone there too (diary entries keep their values)."""
    check_store(store, tracker := products_in_tracker())
    if tracker:
        tracker_json("DELETE", f"/api/link/products/{pid}", request)
        q("DELETE FROM tracker_products WHERE product_id=?", pid)
        state.tracker_products.changed()
        return {"ok": True}
    with tx() as c:
        if not c.execute("DELETE FROM products WHERE id=?", (pid,)).rowcount:
            raise HTTPException(404, "Produkt nicht gefunden")
        run(c, "DELETE FROM ingredient_products WHERE product_id=?", pid)
        own_product_deleted(c, pid)
    try:
        os.remove(f"{config.THUMBS}/p{pid}.jpg")
    except OSError:
        pass
    return {"ok": True}


@router.get("/api/ingredients/unlinked")
def unlinked_ingredients():
    """"Zutaten ohne Produkt" (decision 0079): {missing: the ingredient names without a product, used in the most
    recipes first, each {name, recipes, category}; loose: the names marked as needing none}."""
    table = "tracker_products" if in_tracker() else "ingredient_products"
    linked = {r["key"] for r in q(f"SELECT key FROM {table}")}
    loose = q("SELECT key, name FROM loose_ingredients ORDER BY name COLLATE NOCASE")
    skip = linked | {r["key"] for r in loose}
    missing = [i for i in ingredient_list() if name_key(i["name"]) not in skip]
    missing.sort(key=lambda i: (-i["recipes"], i["name"].casefold()))
    return {"missing": missing, "loose": [r["name"] for r in loose]}


@router.put("/api/ingredients/loose")
def mark_loose(b: LooseIn):
    """An ingredient that needs no product: it keeps counting with general values (decision 0079)."""
    if b.loose:
        q("INSERT OR REPLACE INTO loose_ingredients(key,name) VALUES(?,?)", name_key(b.name), b.name)
    else:
        q("DELETE FROM loose_ingredients WHERE key=?", name_key(b.name))
    return {"name": b.name, "loose": b.loose}


@router.put("/api/ingredients/product")
def link_product(b: ProductLinkIn, request: Request):
    """The product the household uses for an ingredient name, in every recipe (case ignored); one with a
    product needs no "Kein Produkt nötig" any more (decision 0079)."""
    check_store(b.store, tracker := products_in_tracker())
    if b.product_id is not None:
        q("DELETE FROM loose_ingredients WHERE key=?", name_key(b.name))
    if tracker:
        if b.product_id is None:
            q("DELETE FROM tracker_products WHERE key=?", name_key(b.name))
        else:
            tracker_json("GET", f"/api/link/products/{b.product_id}", request)  # 404 if it isn't there
            q("INSERT OR REPLACE INTO tracker_products(key,name,product_id) VALUES(?,?,?)", name_key(b.name), b.name, b.product_id)
        return {"name": b.name, "product_id": b.product_id}
    with tx(immediate=True) as c:
        if b.product_id is None:
            run(c, "DELETE FROM ingredient_products WHERE key=?", name_key(b.name))
        else:
            if not run(c, "SELECT id FROM products WHERE id=?", b.product_id):
                raise HTTPException(404, "Produkt nicht gefunden")
            run(c, "INSERT OR REPLACE INTO ingredient_products(key,name,product_id) VALUES(?,?,?)",
                name_key(b.name), b.name, b.product_id)
    return {"name": b.name, "product_id": b.product_id}
