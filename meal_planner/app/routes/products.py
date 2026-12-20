"""Products (decision 0034): the own ones, or the Ernährungstagebuch's once they live there (decision 0042)."""
import json
import os
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request

from app import config, importer, products, state
from app.db import q, run, tx
from app.models import BarcodePhotoIn, ProductIn, ProductLinkIn, ProductPhotosIn
from app.product_store import (PRODUCT_COLUMNS, duplicate_ean, jpeg_of, local_products, product_out, product_values,
                               store_product_image)
from app.routes.imports import claude_action
from app.tracker_bridge import in_tracker, tracker_json, tracker_product

router = APIRouter()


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


@router.get("/api/products")
def list_products(request: Request):
    """The products by name, each with the ingredient names it is linked to (the Ernährungstagebuch's,
    once they live there)."""
    if not in_tracker():
        return local_products()
    links = {}
    for row in q("SELECT name, product_id FROM tracker_products ORDER BY name"):
        links.setdefault(row["product_id"], []).append(row["name"])
    return [{**tracker_product(p), "ingredients": links.get(p["id"], [])} for p in tracker_json("GET", "/api/link/products", request)]


@router.get("/api/products/lookup")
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


@router.post("/api/products/read", dependencies=[Depends(claude_action)])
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


@router.post("/api/products/barcode", dependencies=[Depends(claude_action)])
def read_barcode_photo(b: BarcodePhotoIn):
    """Digits of a barcode on a photo, for phones whose browser can't decode barcodes itself."""
    try:
        code = importer.read_barcode(b.image)
    except Exception as e:
        raise HTTPException(502, f"Das Foto konnte nicht gelesen werden: {e}") from e
    if not code or not products.valid_ean(code):
        raise HTTPException(422, "Kein Strichcode zu erkennen. Bitte die Nummer eintippen.")
    return {"ean": code}


@router.post("/api/products")
def create_product(b: ProductIn, request: Request):
    if in_tracker():
        made = tracker_json("POST", "/api/link/products", request, json=b.model_dump(), timeout=30)
        state.tracker_products.changed()
        return with_links(tracker_product(made), True)
    data = jpeg_of(b)
    with tx() as c:
        duplicate_ean(c, b.ean)
        pid = run(c, f"INSERT INTO products({','.join(PRODUCT_COLUMNS)},portions,source,created) "
                     f"VALUES({','.join('?' * (len(PRODUCT_COLUMNS) + 3))})", *product_values(b),
                  json.dumps([p.model_dump() for p in b.portions], ensure_ascii=False), b.source, date.today().isoformat())
        store_product_image(c, pid, data)
    return get_product(pid)


@router.get("/api/products/{pid}")
def product(pid: int, request: Request):
    return get_product(pid, request)


@router.put("/api/products/{pid}")
def update_product(pid: int, b: ProductIn, request: Request):
    if in_tracker():
        changed = tracker_json("PUT", f"/api/link/products/{pid}", request, json=b.model_dump(), timeout=30)
        state.tracker_products.changed()
        return with_links(tracker_product(changed), True)
    get_product(pid)
    data = jpeg_of(b)
    with tx() as c:
        duplicate_ean(c, b.ean, pid)
        run(c, f"UPDATE products SET {','.join(k + '=?' for k in PRODUCT_COLUMNS)},portions=?,source=? WHERE id=?",
            *product_values(b), json.dumps([p.model_dump() for p in b.portions], ensure_ascii=False), b.source, pid)
        store_product_image(c, pid, data)
    return get_product(pid)


@router.delete("/api/products/{pid}")
def delete_product(pid: int, request: Request):
    """Delete a product; ingredients linked to it go back to the generic values. In the Ernährungstagebuch
    it is deleted for everyone there too (diary entries keep their values)."""
    if in_tracker():
        tracker_json("DELETE", f"/api/link/products/{pid}", request)
        q("DELETE FROM tracker_products WHERE product_id=?", pid)
        state.tracker_products.changed()
        return {"ok": True}
    with tx() as c:
        if not c.execute("DELETE FROM products WHERE id=?", (pid,)).rowcount:
            raise HTTPException(404, "Produkt nicht gefunden")
        run(c, "DELETE FROM ingredient_products WHERE product_id=?", pid)
    try:
        os.remove(f"{config.THUMBS}/p{pid}.jpg")
    except OSError:
        pass
    return {"ok": True}


@router.put("/api/ingredients/product")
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
