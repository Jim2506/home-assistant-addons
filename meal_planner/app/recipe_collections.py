"""Collections (decision 0011): counts, renaming and deleting with the recipes' memberships (decision 0071)."""
import json
from collections import Counter

from fastapi import HTTPException

from app import ideas
from app.db import run
from app.schema import DEFAULT_COLLECTION, ensure_collection


def get_collection(c, cid):
    row = run(c, "SELECT id,name FROM collections WHERE id=?", cid)
    if not row:
        raise HTTPException(404, "Sammlung nicht gefunden")
    if row[0]["name"].casefold() == DEFAULT_COLLECTION.casefold():
        raise HTTPException(400, f"„{DEFAULT_COLLECTION}“ kann nicht geändert werden")
    return row[0]


def memberships(r):
    """The casefolded names of all collections a recipe row is in: its own and also_in (decision 0071)."""
    return {(r["collection"] or "").casefold(), *(n.casefold() for n in json.loads(r["also_in"] or "[]"))}


def overview(c):
    """Collections with recipe count and up to 3 newest thumbnails; the default first, then by creation.
    An empty default collection is left out. A recipe counts in each of its collections; alone: the recipes
    that are in this collection only (they go to the default one when it is deleted)."""
    cols = run(c, "SELECT id, name FROM collections ORDER BY name <> ?, id", DEFAULT_COLLECTION)
    rows = run(c, "SELECT collection, also_in, thumbnail FROM recipes ORDER BY id DESC")
    count, alone, thumbs = Counter(), Counter(), {}
    for r in rows:
        names = memberships(r)
        count.update(names)
        if len(names) == 1:
            alone.update(names)
        for n in names:
            if r["thumbnail"]:
                thumbs.setdefault(n, []).append(r["thumbnail"])
    out = []
    for col in cols:
        key = col["name"].casefold()
        if count[key] or key != DEFAULT_COLLECTION.casefold():
            out.append({**col, "count": count[key], "alone": alone[key], "thumbs": thumbs.get(key, [])[:3]})
    return out


def refuse_taken(c, name, cid=None):
    if dup := run(c, "SELECT name FROM collections WHERE name=? AND id IS NOT ?", name, cid):
        raise HTTPException(409, f"Die Sammlung „{dup[0]['name']}“ gibt es schon")


def create(c, name):
    refuse_taken(c, name)
    return run(c, "INSERT INTO collections(name) VALUES(?)", name)


def rename(c, cid, name):
    """Renames and moves its recipes along; a case-only rename of the same collection is allowed."""
    old = get_collection(c, cid)
    refuse_taken(c, name, cid)
    run(c, "UPDATE collections SET name=? WHERE id=?", name, cid)
    run(c, "UPDATE recipes SET collection=? WHERE collection=? COLLATE NOCASE", name, old["name"])
    for r in run(c, "SELECT id, also_in FROM recipes WHERE also_in IS NOT NULL"):
        also = json.loads(r["also_in"])
        renamed = [name if n.casefold() == old["name"].casefold() else n for n in also]
        if renamed != also:
            run(c, "UPDATE recipes SET also_in=? WHERE id=?", json.dumps(renamed, ensure_ascii=False), r["id"])
    ideas.rename_in_fill_options(c, old["name"], name)


def delete(c, cid):
    """Deletes a collection. A recipe in other collections too stays there (the first of them becomes its own);
    a recipe only in this one moves to the default collection (decision 0071). → how many moved."""
    old = get_collection(c, cid)
    gone = old["name"].casefold()
    moved = 0
    for r in run(c, "SELECT id, collection, also_in FROM recipes"):
        also = json.loads(r["also_in"] or "[]")
        left = [n for n in also if n.casefold() != gone]
        main = r["collection"]
        if (main or "").casefold() == gone:
            if left:
                main, left = left[0], left[1:]
            else:
                main, moved = ensure_collection(c, DEFAULT_COLLECTION), moved + 1
        if main != r["collection"] or left != also:
            run(c, "UPDATE recipes SET collection=?, also_in=? WHERE id=?",
                main, json.dumps(left, ensure_ascii=False) if left else None, r["id"])
    run(c, "DELETE FROM collections WHERE id=?", cid)
    return moved
