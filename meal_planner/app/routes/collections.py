"""Collections (decision 0011) and ingredient names over all recipes (decision 0016)."""
from fastapi import APIRouter

from app import recipe_collections, recipes, similar
from app.db import tx
from app.models import CollectionIn, MergeIn
from app.recipes import ingredient_list

router = APIRouter()


# --- Collections ---------------------------------------------------------------

@router.get("/api/collections")
def collections():
    """Collections with recipe count and up to 3 newest thumbnails (recipe_collections.overview)."""
    with tx() as c:
        return recipe_collections.overview(c)


@router.post("/api/collections")
def create_collection(b: CollectionIn):
    with tx(immediate=True) as c:
        cid = recipe_collections.create(c, b.name)
    return {"id": cid, "name": b.name}


@router.put("/api/collections/{cid}")
def rename_collection(cid: int, b: CollectionIn):
    """Rename and move its recipes along; a case-only rename of the same collection is allowed."""
    with tx(immediate=True) as c:  # the name is checked, then written (BUG-143)
        recipe_collections.rename(c, cid, b.name)
    return {"id": cid, "name": b.name}


@router.delete("/api/collections/{cid}")
def delete_collection(cid: int):
    """Delete a collection. A recipe in other collections too stays there (the first of them becomes its own);
    a recipe only in this one moves to the default collection (decision 0071). moved: those."""
    with tx(immediate=True) as c:
        return {"moved": recipe_collections.delete(c, cid)}


# --- Ingredients (decision 0016) -----------------------------------------------

@router.get("/api/ingredients")
def ingredients():
    """Ingredient names over all recipes, case ignored: most used spelling, number of recipes, main category."""
    return ingredient_list()


@router.get("/api/ingredients/suggestions")
def ingredient_suggestions():
    """Groups of names that are probably the same ingredient, for the ingredients page."""
    return similar.suggestions(ingredient_list())


@router.post("/api/ingredients/merge")
def merge_ingredients(b: MergeIn):
    """Rename all given ingredients (case ignored) to target in every recipe (recipes.merge_ingredients)."""
    with tx(immediate=True) as c:  # every recipe is read, then written back: none may be saved in between (BUG-143)
        return {"recipes": recipes.merge_ingredients(c, b.names, b.target)}
