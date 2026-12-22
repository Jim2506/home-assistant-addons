"""Products: the shared list, scanning, Open Food Facts, reading photos and estimates. Some handlers
are also registered for the Essensplaner (routes/link.py)."""
import json
import os
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, ValidationError

from app import bls, claude, config, llm, products
from app.catalog import (
    PRODUCT_COLUMNS, duplicate_ean, get_product, insert_product, jpeg_of, name_rank, product_out, product_values,
    store_product_image, word_in,
)
from app.db import q, run, tx
from app.models import BarcodePhotoIn, BlsPickIn, EstimateIn, OffPickIn, ProductIn, ProductPhotosIn
from app.nutrition import BASIS_KEYS
from app.persons import Person

router = APIRouter()


def claude_action(me: Person):
    """Counts one Claude action of the person before the route runs (decision 0050)."""
    claude.spend_or_429(me["id"])

SEARCH_SHOWN = 30


@router.get("/api/products")
def list_products(me: Person, text: Annotated[str, Query(alias="q", max_length=200)] = ""):
    """All products by name, or with ?q= the ones whose name or brand contains every word, those this
    person entered most often first, then by how the name fits the first word (name_rank: "Lauch/Porree",
    "Frühlingszwiebel/Lauchzwiebel", "Knoblauch"); a plural finds the singular. favorite: in this person's favourites."""
    words = [w.casefold() for w in text.split()]
    rows = q("SELECT p.*, (SELECT count(*) FROM entries e WHERE e.product_id=p.id AND e.person_id=? AND e.deleted=0) used, "
             "EXISTS(SELECT 1 FROM favorites f WHERE f.product_id=p.id AND f.person_id=?) favorite "
             "FROM products p ORDER BY p.name COLLATE NOCASE, p.brand COLLATE NOCASE", me["id"], me["id"])
    if words:  # in Python: SQLite's lower() and LIKE only fold ASCII, not Ä/Ö/Ü
        rows = [r for r in rows if all(word_in(w, f"{r['name']} {r['brand'] or ''}".casefold()) for w in words)]
        rows = sorted(rows, key=lambda r: (-r["used"], name_rank(r["name"], words[0])))[:SEARCH_SHOWN]
    return [product_out(r) | {"favorite": bool(r["favorite"])} for r in rows]


@router.get("/api/products/lookup")
def lookup_product(ean: str, me: Person):
    """A scanned EAN: the own product ({product}), else a draft from Open Food Facts ({draft}), else 404."""
    ean = "".join(ean.split())
    if not products.valid_ean(ean):
        raise HTTPException(400, "Ungültige EAN-Nummer. Bitte die Ziffern unter dem Strichcode prüfen.")
    if own := q("SELECT id FROM products WHERE ean=?", ean):
        return {"product": get_product(own[0]["id"], me)}
    try:
        draft = products.lookup_off(ean)
    except products.Busy as e:
        raise HTTPException(429, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    if not draft:
        raise HTTPException(404, "Produkt nicht gefunden")
    return {"draft": draft}


@router.get("/api/products/off")
def search_off(text: Annotated[str, Field(min_length=2, max_length=100)], auto: bool = False):
    """Open Food Facts products by name (drafts, not saved). Open Food Facts allows only a few searches a
    minute: the app searches there by itself (auto) only after a pause in typing and when few own products
    match, and such searches leave some of the minute's for a tap (decision 0079)."""
    try:
        return products.search_off(text.strip(), auto=auto)
    except products.Busy as e:
        raise HTTPException(429, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e


@router.post("/api/products/off")
def save_off_product(b: OffPickIn, me: Person):
    """A product picked from the Open Food Facts search: the own one with this EAN, else saved from Open Food Facts."""
    if own := q("SELECT id FROM products WHERE ean=?", b.ean):
        return get_product(own[0]["id"], me)
    try:
        draft = products.lookup_off(b.ean)
    except products.Busy as e:
        raise HTTPException(429, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    if not draft or not draft["name"]:
        raise HTTPException(404, "Produkt nicht gefunden")
    draft.pop("thumb_url", None)
    try:
        product = ProductIn(**draft)
    except ValidationError as e:
        raise HTTPException(502, "Open Food Facts liefert für dieses Produkt unbrauchbare Daten.") from e
    return get_product(insert_product(product), me)


@router.get("/api/products/bls")
def search_bls(text: Annotated[str, Field(min_length=2, max_length=100)]):
    """Foods of the Bundeslebensmittelschlüssel by name (drafts, not saved; decision 0080), without those that are
    products here already. Local: no limits, no connection to the outside."""
    have = {r["name"].casefold() for r in q("SELECT name FROM products WHERE ean IS NULL")}
    return bls.search(text.strip(), have)


@router.post("/api/products/bls")
def save_bls_product(b: BlsPickIn, me: Person):
    """A food picked from the BLS search: the product of that name without EAN if there is one, else saved
    (source "generic", like the general foods)."""
    if not (draft := bls.food(b.code)):
        raise HTTPException(404, "Lebensmittel nicht gefunden")
    if same := q("SELECT id FROM products WHERE ean IS NULL AND name=?", draft["name"]):
        return get_product(same[0]["id"], me)
    draft.pop("bls_code")
    return get_product(insert_product(ProductIn(**draft)), me)


@router.post("/api/products/read", dependencies=[Depends(claude_action)])
def read_product_photos(b: ProductPhotosIn):
    """Photos of the front and the nutrition table -> a draft (not saved); takes a few seconds."""
    try:
        d = llm.read_product(b.images)
    except Exception as e:
        raise HTTPException(502, f"Die Fotos konnten nicht gelesen werden: {e}") from e
    if not (draft := products.photo_draft(d)):
        raise HTTPException(422, "Auf den Fotos ist kein Produkt zu erkennen.")
    return {"draft": draft}


@router.post("/api/products/barcode", dependencies=[Depends(claude_action)])
def read_barcode_photo(b: BarcodePhotoIn):
    """Digits of a barcode on a photo, for phones whose browser can't decode barcodes itself."""
    try:
        code = llm.read_barcode(b.image)
    except Exception as e:
        raise HTTPException(502, f"Das Foto konnte nicht gelesen werden: {e}") from e
    if not code or not products.valid_ean(code):
        raise HTTPException(422, "Kein Strichcode zu erkennen. Bitte die Nummer eintippen.")
    return {"ean": code}


@router.post("/api/products/estimate", dependencies=[Depends(claude_action)])
def estimate_food(b: EstimateIn):
    """A generic food without package ("Kartoffeln") -> a draft with values estimated by the model (not saved)."""
    try:
        draft = llm.food_draft(llm.estimate_food(b.name))
    except Exception as e:
        raise HTTPException(502, f"Die Werte konnten nicht geschätzt werden: {e}") from e
    if not draft or draft["kcal"] is None:
        raise HTTPException(422, f"Für „{b.name}“ lassen sich keine Werte schätzen.")
    return {"draft": draft}


@router.post("/api/products")
def create_product(b: ProductIn, me: Person):
    return get_product(insert_product(b), me)


@router.get("/api/products/{pid}")
def product(pid: int, me: Person):
    return get_product(pid, me)


@router.put("/api/products/{pid}")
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
        # Recipes follow the product (unlike the diary): their items get its new name, picture and values,
        # and the weight of a piece, package or portion as it is now; one whose portion is gone keeps its
        # grams, as an amount in g (review NT-7).
        basis = {k: p[k] for k in BASIS_KEYS}
        for i in run(c, "SELECT recipe_id, pos, amount, unit, portion, grams FROM recipe_items WHERE product_id=?", pid):
            per_unit = products.unit_grams(basis, i["unit"], i["portion"])
            amount, unit, portion, grams = ((i["amount"], i["unit"], i["portion"], round(i["amount"] * per_unit, 1)) if per_unit
                                            else (i["grams"], "g", None, i["grams"]))
            run(c, "UPDATE recipe_items SET name=?, brand=?, image=?, basis=?, amount=?, unit=?, portion=?, grams=? "
                   "WHERE recipe_id=? AND pos=?", p["name"], p["brand"], p["image"], json.dumps(basis, ensure_ascii=False),
                amount, unit, portion, grams, i["recipe_id"], i["pos"])
    return get_product(pid, me)


@router.delete("/api/products/{pid}")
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
        os.remove(f"{config.THUMBS}/p{pid}.jpg")
    except OSError:
        pass
    return {"ok": True}
