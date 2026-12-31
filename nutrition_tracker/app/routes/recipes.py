"""Persons and own recipes (decision 0039)."""
import json
import os
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.db import q, run, tx
from app.models import RecipeIn, SharingIn
from app.persons import Person, other_persons
from app.recipes import (VISIBLE, copy_recipe_image, drop_recipe_image, get_recipe, image_path, item_rows, recipe_photo,
                         save_items, store_recipe_image, visible_recipes)

router = APIRouter()


@router.get("/api/persons")
def persons(me: Person):
    """The other persons of this installation (opened the tracker at least once), to share recipes with."""
    return other_persons(me)


@router.get("/api/recipes")
def list_recipes(me: Person, text: Annotated[str, Query(alias="q", max_length=200)] = ""):
    """Own recipes and those shared with this person, by name; with ?q= those containing every word."""
    words = [w.casefold() for w in text.split()]
    return [r for r in visible_recipes(me) if all(w in r["name"].casefold() for w in words)]


@router.get("/api/recipes/{rid}")
def recipe(rid: int, me: Person):
    return get_recipe(rid, me)


@router.get("/thumbs/r{rid:int}.jpg")
def recipe_picture(rid: int, me: Person):
    """A recipe's picture, only for those who see the recipe or ate it (decision 0082): the ids are
    sequential, so the open picture folder would show private recipes' pictures to everyone."""
    seen = q(f"SELECT 1 FROM recipes r WHERE r.id=? AND {VISIBLE}", rid, me["id"], me["id"]) or \
        q("SELECT 1 FROM entries WHERE person_id=? AND image LIKE ? LIMIT 1", me["id"], f"thumbs/r{rid}.jpg%")
    if not seen or not os.path.isfile(image_path(rid)):
        raise HTTPException(404, "Bild nicht gefunden")
    return FileResponse(image_path(rid), media_type="image/jpeg")


@router.post("/api/recipes")
def create_recipe(b: RecipeIn, me: Person):
    """A new recipe; private to its creator until shared."""
    photo = recipe_photo(b)
    now = datetime.now().isoformat(timespec="seconds")
    with tx(immediate=True) as c:
        rows = item_rows(b, [])  # reads the products: none may change or go until the recipe is saved (BUG-145)
        rid = run(c, "INSERT INTO recipes(owner_id,name,servings,total_grams,shared_all,created,updated) VALUES(?,?,?,?,0,?,?)",
                  me["id"], b.name, b.servings, b.total_grams, now, now)
        save_items(c, rid, rows)
        if photo:
            store_recipe_image(c, rid, photo)
    return get_recipe(rid, me)


@router.put("/api/recipes/{rid}")
def update_recipe(rid: int, b: RecipeIn, me: Person):
    """Only the creator changes a recipe; diary entries keep the values they were entered with."""
    get_recipe(rid, me, own=True)
    photo = recipe_photo(b)
    with tx(immediate=True) as c:
        old = get_recipe(rid, me, own=True)  # again: changed or deleted since
        old_items = [{**i, "basis": json.loads(i["basis"])} for i in run(c, "SELECT * FROM recipe_items WHERE recipe_id=?", rid)]
        rows = item_rows(b, old_items)  # reads the products: none may change or go until the recipe is saved (BUG-145)
        run(c, "UPDATE recipes SET name=?, servings=?, total_grams=?, updated=? WHERE id=?",
            b.name, b.servings, b.total_grams, datetime.now().isoformat(timespec="seconds"), old["id"])
        save_items(c, rid, rows)
        if photo:
            store_recipe_image(c, rid, photo)
        elif b.drop_photo:
            drop_recipe_image(c, rid)
    return get_recipe(rid, me)


@router.delete("/api/recipes/{rid}")
def delete_recipe(rid: int, me: Person):
    """Delete for everyone it is shared with; diary entries keep their values."""
    get_recipe(rid, me, own=True)
    with tx() as c:
        for table in ("recipe_items", "recipe_shares", "recipe_favorites"):
            run(c, f"DELETE FROM {table} WHERE recipe_id=?", rid)
        run(c, "DELETE FROM recipes WHERE id=?", rid)
        run(c, "UPDATE entries SET recipe_id=NULL WHERE recipe_id=?", rid)
        # Entries keep their values, not the picture that goes now (like a deleted product's)
        run(c, "UPDATE entries SET image=NULL WHERE image LIKE ?", f"thumbs/r{rid}.jpg%")
    try:
        os.remove(image_path(rid))
    except OSError:
        pass
    return {"ok": True}


@router.put("/api/recipes/{rid}/sharing")
def share_recipe(rid: int, b: SharingIn, me: Person):
    """With everyone in this installation, with chosen persons, or private again. Never beyond this HA."""
    wanted = set(b.persons) - {me["id"]}
    with tx(immediate=True) as c:  # checked, then shared: it may be deleted on another device right now (BUG-149)
        get_recipe(rid, me, own=True)
        if wanted - {p["id"] for p in other_persons(me)}:
            raise HTTPException(400, "Unbekannte Person.")
        run(c, "UPDATE recipes SET shared_all=? WHERE id=?", int(b.all), rid)
        run(c, "DELETE FROM recipe_shares WHERE recipe_id=?", rid)
        for pid in sorted(wanted):
            run(c, "INSERT INTO recipe_shares(recipe_id, person_id) VALUES(?,?)", rid, pid)
    return get_recipe(rid, me)


@router.post("/api/recipes/{rid}/copy")
def copy_recipe(rid: int, me: Person):
    """"Als eigenes Rezept kopieren": a private copy to change; the own one gets "(Kopie)" in its name."""
    now = datetime.now().isoformat(timespec="seconds")
    with tx(immediate=True) as c:  # read, then copied: its creator may delete or change it right now (BUG-146)
        r = get_recipe(rid, me)
        new = run(c, "INSERT INTO recipes(owner_id,name,servings,total_grams,shared_all,created,updated) VALUES(?,?,?,?,0,?,?)",
                  me["id"], f"{r['name']} (Kopie)"[:200] if r["mine"] else r["name"], r["servings"], r["total_grams"], now, now)
        run(c, "INSERT INTO recipe_items(recipe_id,pos,product_id,name,brand,image,amount,unit,portion,grams,basis) "
               "SELECT ?,pos,product_id,name,brand,image,amount,unit,portion,grams,basis FROM recipe_items WHERE recipe_id=?", new, rid)
        copy_recipe_image(c, rid, new)
    return get_recipe(new, me)


@router.put("/api/recipes/{rid}/favorite")
def add_recipe_favorite(rid: int, me: Person):
    with tx(immediate=True) as c:  # checked, then marked: its creator may delete it right now (BUG-149)
        get_recipe(rid, me)
        run(c, "INSERT OR IGNORE INTO recipe_favorites(person_id, recipe_id) VALUES(?,?)", me["id"], rid)
    return {"ok": True}


@router.delete("/api/recipes/{rid}/favorite")
def remove_recipe_favorite(rid: int, me: Person):
    q("DELETE FROM recipe_favorites WHERE person_id=? AND recipe_id=?", me["id"], rid)
    return {"ok": True}
