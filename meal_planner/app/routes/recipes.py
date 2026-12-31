"""Recipes: list, create, edit, notes, rating, photo, delete."""
import json
import os
import time
from datetime import date

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app import categories, config
from app.db import q, run, tx
from app.product_data import write_picture
from app.models import NotesIn, RatingIn, RecipeIn
from app.recipes import facts_json, get_recipe, parse_recipe, recipe_values, seasons_json
from app.routes.imports import person_of
from app.schema import also_in_json, ensure_collection
from app.shopping import rebuild_list
from app.tidy import carry_over, renames

router = APIRouter()


@router.get("/api/recipes")
def recipes():
    """Newest first. last_cooked: the latest planned day up to today (None: never planned so far)."""
    return [parse_recipe(r) for r in q(
        "SELECT r.*, (SELECT MAX(p.day) FROM plan p WHERE p.recipe_id=r.id AND p.day<=?) last_cooked "
        "FROM recipes r ORDER BY r.id DESC", date.today().isoformat())]


@router.post("/api/recipes")
def create_recipe(b: RecipeIn, request: Request):
    categories.fill(b.ingredients, person_of(request))
    with tx() as c:
        # Names typed by hand are the household's own: the bulk tidying leaves them (decision 0068).
        main = ensure_collection(c, b.collection)
        rid = run(c, "INSERT INTO recipes(title,servings,collection,source_url,ingredients,steps,tags,facts,tidied,also_in,seasons) "
                     "VALUES(?,?,?,?,?,?,?,?,1,?,?)",
                  *recipe_values(b, main), json.dumps(b.tags or [], ensure_ascii=False),
                  facts_json(b.facts), also_in_json(c, b.also_in, main), seasons_json(b.seasons))
    return get_recipe(rid)


@router.put("/api/recipes/{rid}")
def update_recipe(rid: int, b: RecipeIn, request: Request):
    categories.fill(b.ingredients, person_of(request))
    with tx(immediate=True) as c:
        old = run(c, "SELECT ingredients, also_in FROM recipes WHERE id=?", rid)
        main = ensure_collection(c, b.collection)
        cur = c.execute("UPDATE recipes SET title=?,servings=?,collection=?,source_url=?,ingredients=?,steps=?,servings_guessed=0 WHERE id=?",
                        (*recipe_values(b, main), rid))
        if not cur.rowcount:
            raise HTTPException(404, "Rezept nicht gefunden")
        # The other collections: as sent, or as they were (without the new main collection).
        also = b.also_in if b.also_in is not None else json.loads(old[0]["also_in"] or "[]")
        run(c, "UPDATE recipes SET also_in=? WHERE id=?", also_in_json(c, also, main), rid)
        if b.tags is not None:
            run(c, "UPDATE recipes SET tags=? WHERE id=?", json.dumps(b.tags, ensure_ascii=False), rid)
        if "facts" in b.model_fields_set:
            run(c, "UPDATE recipes SET facts=? WHERE id=?", facts_json(b.facts), rid)
        if "seasons" in b.model_fields_set:
            run(c, "UPDATE recipes SET seasons=? WHERE id=?", seasons_json(b.seasons), rid)
        # A renamed ingredient keeps what was left off for this recipe on the list and marked as frozen in the
        # plan (decision 0075); its product links and the pantry go along only when the editor took the tidied
        # ingredients (decision 0068): by hand, a new name may as well be another ingredient.
        carry_over(c, rid, renames(json.loads(old[0]["ingredients"]), [i.model_dump() for i in b.ingredients]), links=bool(b.tidied))
        if b.tidied:
            run(c, "UPDATE recipes SET tidied=1 WHERE id=?", rid)
        rebuild_list(c)  # ingredients or servings may have changed for recipes on the list
    return get_recipe(rid)


@router.get("/api/recipes/{rid}")
def recipe(rid: int):
    """One recipe; its ingredients carry the linked product, nutrition is the value to show (decision 0034)."""
    return get_recipe(rid)


@router.put("/api/recipes/{rid}/notes")
def set_notes(rid: int, b: NotesIn):
    """The household's own notes ("nächstes Mal weniger Salz"); kept apart from the editor like the rating."""
    with tx() as c:
        if not c.execute("UPDATE recipes SET notes=? WHERE id=?", (b.notes or None, rid)).rowcount:
            raise HTTPException(404, "Rezept nicht gefunden")
    return {"id": rid, "notes": b.notes or None}


@router.put("/api/recipes/{rid}/rating")
def rate_recipe(rid: int, b: RatingIn):
    """Set the household's 1-5 star rating; kept separate so the editor doesn't overwrite it."""
    with tx() as c:
        if not c.execute("UPDATE recipes SET rating=? WHERE id=?", (b.rating, rid)).rowcount:
            raise HTTPException(404, "Rezept nicht gefunden")
    return {"id": rid, "rating": b.rating}


@router.put("/api/recipes/{rid}/photo")
async def set_photo(rid: int, request: Request):
    """Own photo for a recipe: the raw JPEG as body (the frontend scales and converts it).
    Replaces the imported picture. The ?v= in the stored URL makes phones load the new file.
    Reads the body in pieces and stops at the limit; the database and the file are written in a worker
    thread, not on the event loop (review MP-7)."""
    if not await run_in_threadpool(q, "SELECT id FROM recipes WHERE id=?", rid):
        raise HTTPException(404, "Rezept nicht gefunden")
    too_big = HTTPException(413, "Das Foto ist zu groß (höchstens 5 MB).")
    if int("0" + "".join(c for c in request.headers.get("content-length", "") if c.isdigit())) > config.PHOTO_MAX_BYTES:
        raise too_big
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > config.PHOTO_MAX_BYTES:
            raise too_big
    return await run_in_threadpool(store_photo, rid, bytes(data))


def store_photo(rid, data):
    if not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(415, "Das Foto muss ein JPEG-Bild sein.")
    url = f"thumbs/{rid}.jpg?v={time.time_ns() // 1_000_000}"
    with tx(immediate=True) as c:
        if not c.execute("UPDATE recipes SET thumbnail=? WHERE id=?", (url, rid)).rowcount:
            raise HTTPException(404, "Rezept nicht gefunden")  # deleted while the photo was uploaded (BUG-148)
        write_picture(f"{config.THUMBS}/{rid}.jpg", data)
    return {"thumbnail": url}


@router.delete("/api/recipes/{rid}/photo")
def del_photo(rid: int):
    with tx(immediate=True) as c:  # row and file in one: another device may save a new photo right now (BUG-151)
        if not c.execute("UPDATE recipes SET thumbnail=NULL WHERE id=?", (rid,)).rowcount:
            raise HTTPException(404, "Rezept nicht gefunden")
        try:
            os.remove(f"{config.THUMBS}/{rid}.jpg")
        except OSError:
            pass
    return {"thumbnail": None}


@router.delete("/api/recipes/{rid}")
def del_recipe(rid: int):
    with tx() as c:
        run(c, "DELETE FROM shopping_recipes WHERE recipe_id=?", rid)
        run(c, "DELETE FROM plan WHERE recipe_id=?", rid)
        run(c, "DELETE FROM recipes WHERE id=?", rid)
        rebuild_list(c)
    try:
        os.remove(f"{config.THUMBS}/{rid}.jpg")
    except OSError:
        pass
    return {"ok": True}
