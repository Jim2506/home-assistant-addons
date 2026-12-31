"""Products: the shared list, scanning, Open Food Facts, reading photos and estimates. Some handlers
are also registered for the Essensplaner (routes/link.py)."""
import os
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, ValidationError

from app import bls, claude, config, llm, products
from app.catalog import get_product, insert_product, name_rank, product_out, recipes_follow, word_in
from app.db import q, run, tx
from app.models import BarcodePhotoIn, BlsPickIn, EstimateIn, OffPickIn, ProductPhotosIn
from app.off import deadline
from app.persons import Person
from app.product_data import ProductIn, jpeg_of, same_product, write_product

router = APIRouter()


def claude_action(me):
    """Counts one Claude action of the person (decision 0050). Called in the handler, not as a route
    dependency: that would run before the body is validated (BUG-001)."""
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
    until = deadline()  # for lookup and picture together (BUG-078)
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
    except ValidationError as e:  # final for this EAN, not a service that may work later: the app stops waiting (BUG-037)
        raise HTTPException(422, "Open Food Facts liefert für dieses Produkt unbrauchbare Daten.") from e
    picture = jpeg_of(product, until)
    with tx(immediate=True) as c:  # someone else may have saved it while Open Food Facts answered (BUG-070)
        pid = same_product(c, product)
        if pid is None:
            pid = write_product(c, product, picture)
    return get_product(pid, me)


@router.get("/api/products/bls")
def search_bls(text: Annotated[str, Field(min_length=2, max_length=100)]):
    """Foods of the Bundeslebensmittelschlüssel by name (drafts, not saved; decision 0080), without those that are
    products here already. Local: no limits, no connection to the outside."""
    have = {r["name"].casefold() for r in q("SELECT name FROM products WHERE ean IS NULL")}
    return bls.search(text.strip(), have)


@router.post("/api/products/bls")
def save_bls_product(b: BlsPickIn, me: Person):
    """A food picked from the BLS search: the product of that code, or of that name without EAN, if there is
    one, else saved (source "generic", like the general foods, with its BLS code)."""
    if not (draft := bls.food(b.code)):
        raise HTTPException(404, "Lebensmittel nicht gefunden")
    draft.pop("bls_code")
    product = ProductIn(**draft)
    with tx(immediate=True) as c:  # checked and inserted in one: someone may pick the same food right now (BUG-084)
        if same := run(c, "SELECT id FROM products WHERE bls_code=? OR (ean IS NULL AND name=?) ORDER BY bls_code IS NULL",
                       b.code, product.name):
            pid = same[0]["id"]
        else:
            pid = write_product(c, product, None)
            run(c, "UPDATE products SET bls_code=? WHERE id=?", b.code, pid)
    return get_product(pid, me)


@router.post("/api/products/read")
def read_product_photos(b: ProductPhotosIn, me: Person):
    """Photos of the front and the nutrition table -> a draft (not saved); takes a few seconds."""
    claude_action(me)
    try:
        d = llm.read_product(b.images)
    except Exception as e:
        raise HTTPException(502, f"Die Fotos konnten nicht gelesen werden: {claude.error_text(e)}") from e
    if not (draft := products.photo_draft(d)):
        raise HTTPException(422, "Auf den Fotos ist kein Produkt zu erkennen.")
    return {"draft": draft}


@router.post("/api/products/barcode")
def read_barcode_photo(b: BarcodePhotoIn, me: Person):
    """Digits of a barcode on a photo, for phones whose browser can't decode barcodes itself."""
    claude_action(me)
    try:
        code = llm.read_barcode(b.image)
    except Exception as e:
        raise HTTPException(502, f"Das Foto konnte nicht gelesen werden: {claude.error_text(e)}") from e
    if not code or not products.valid_ean(code):
        raise HTTPException(422, "Kein Strichcode zu erkennen. Bitte die Nummer eintippen.")
    return {"ean": code}


@router.post("/api/products/estimate")
def estimate_food(b: EstimateIn, me: Person):
    """A generic food without package ("Kartoffeln") -> a draft with values estimated by the model (not saved)."""
    claude_action(me)
    try:
        draft = llm.food_draft(llm.estimate_food(b.name))
    except Exception as e:
        raise HTTPException(502, f"Die Werte konnten nicht geschätzt werden: {claude.error_text(e)}") from e
    if not draft or draft["kcal"] is None:
        raise HTTPException(422, f"Für „{b.name}“ lassen sich keine Werte schätzen.")
    return {"draft": draft}


@router.post("/api/products")
def create_product(b: ProductIn, me: Person):
    return get_product(insert_product(b), me)


@router.get("/api/products/{pid}")
def product(pid: int, me: Person):
    return get_product(pid, me)


def refuse_kcal_gone(c, pid, me):
    """Recipes follow their products and would count an item without kcal as 0 (BUG-036): a product own
    recipes use keeps its kcal. Names the recipes this person sees; others' private ones only counted."""
    rows = run(c, "SELECT r.name, r.owner_id, r.shared_all, EXISTS(SELECT 1 FROM recipe_shares s WHERE s.recipe_id=r.id "
                  "AND s.person_id=?) shared FROM recipes r WHERE r.id IN (SELECT recipe_id FROM recipe_items WHERE product_id=?) "
                  "ORDER BY r.name COLLATE NOCASE", me["id"], pid)
    if not rows:
        return
    names = [r["name"] for r in rows if r["owner_id"] == me["id"] or r["shared_all"] or r["shared"]]
    if hidden := len(rows) - len(names):
        names.append("1 weiteres" if hidden == 1 else f"{hidden} weitere")
    name = run(c, "SELECT name FROM products WHERE id=?", pid)[0]["name"]
    raise HTTPException(400, f"„{name}“ steckt in Rezepten ({', '.join(names)}). Ohne kcal lassen sie sich nicht mehr berechnen.")


@router.put("/api/products/{pid}")
def update_product(pid: int, b: ProductIn, me: Person):
    """Changes the product; diary entries keep the values they were entered with."""
    get_product(pid)
    data = jpeg_of(b)
    with tx(immediate=True) as c:  # EAN and recipes are checked, then written: someone else may save right now (BUG-092)
        old = get_product(pid)  # again: changed or deleted while the picture loaded (BUG-144)
        if b.kcal is None and old["kcal"] is not None:  # removing them; one without kcal from before may change
            refuse_kcal_gone(c, pid, me)
        write_product(c, b, data, pid)
        recipes_follow(c, pid)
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
