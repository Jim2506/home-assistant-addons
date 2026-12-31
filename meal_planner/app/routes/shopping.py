"""The shopping list and the pantry staples (decision 0027).

The list is driven by shopping_recipes; see .docs/decisions/0007-per-recipe-shopping-list.md. The rules are
in app/shopping.py.
"""
from fastapi import APIRouter, HTTPException

from app import categories, shopping as service
from app.db import tx
from app.models import CheckByKeyIn, ClearIn, ItemEditIn, ItemIn, ListRecipeIn, ListServingsIn, PantryIn, RangeIn, RestoreIn
from app.names import name_key
from app.shopping import add_manual, pantry_list, restore_state

router = APIRouter()


@router.get("/api/shopping")
def shopping():
    """Recipes on the list plus visible items (categories in store-walk order, not alphabetical).
    pantry: pantry staples the list recipes need but that were left off, as a reminder to check them.
    frequent: items often added by hand that aren't on the list (decision 0030)."""
    with tx() as c:
        return service.list_view(c)


@router.post("/api/shopping/recipes")
def add_list_recipe(b: ListRecipeIn):
    with tx(immediate=True) as c:  # the same plan entry twice at once (double tap): one list recipe
        if b.plan_id is not None:
            return {"id": service.list_plan_entry(c, b.plan_id, b.servings, b.excluded)}
        if b.recipe_id is not None:
            return {"id": service.list_recipe(c, b.recipe_id, b.servings, b.excluded)}
    raise HTTPException(400, "Planeintrag oder Rezept nötig")


@router.post("/api/shopping/recipes/range")
def add_list_range(b: RangeIn):
    """Put all plan entries in [start, end) on the list that aren't on it yet, without their
    pantry staples. Leftover entries are skipped: their cook day buys for them."""
    with tx(immediate=True) as c:  # the same week twice at once: each entry once (BUG-143)
        ids = service.list_range(c, b.start, b.end)
    return {"added": len(ids), "ids": ids}


@router.put("/api/shopping/recipes/{lid}")
def set_list_servings(lid: int, b: ListServingsIn):
    """Servings to buy and/or left-off ingredients for one recipe on the list; the plan entry
    keeps its own servings."""
    with tx(immediate=True) as c:
        service.change_list_recipe(c, lid, b.servings, b.excluded)
    return {"ok": True}


# --- Pantry (decision 0027) ----------------------------------------------------

@router.get("/api/pantry")
def pantry():
    """Pantry staples: unticked by default when a recipe goes on the list."""
    return pantry_list()


@router.put("/api/pantry")
def set_pantry(b: PantryIn):
    with tx() as c:
        service.set_pantry(c, b.name, b.have)
    return pantry_list()


@router.delete("/api/shopping/recipes/{lid}")
def del_list_recipe(lid: int):
    """Answers the removed recipe and the state of the derived items, for undo (restore)."""
    with tx(immediate=True) as c:
        return {"ok": True, **service.remove_list_recipe(c, lid)}


@router.post("/api/shopping/restore")
def restore_list(b: RestoreIn):
    """Undo of a removal (decision 0048): recipes not on the list again (and whose plan entry and recipe
    still exist) come back, manual items not on the list come back, derived items get their state back."""
    with tx(immediate=True) as c:
        service.once(c, b.change_id, lambda: restore_state(c, b.recipes, b.items))
    return {"ok": True}


@router.post("/api/shopping")
def add_item(b: ItemIn):
    """An item by hand: the category known for its name, else it waits to be sorted in (decision 0077)."""
    name = b.name.strip()
    if not name:
        raise HTTPException(400, "Name fehlt")
    category = categories.known().get(name_key(name))
    with tx(immediate=True) as c:
        return service.once(c, b.change_id, lambda: {"id": add_manual(c, name, category)})


@router.put("/api/shopping/item")
def edit_item(b: ItemEditIn):
    """Change an item of the list, all its units (decision 0077); see shopping.edit_item."""
    quantity = (b.amount, b.unit) if {"amount", "unit"} & b.model_fields_set else None
    with tx(immediate=True) as c:
        service.edit_item(c, b.name, b.category, quantity)
    return {"ok": True}


@router.post("/api/shopping/clear")
def clear_items(b: ClearIn):
    """Removes those of the named items that are checked: what another phone has just checked stays (BUG-167).
    Manual ones are deleted; derived ones are hidden (see rebuild_list). The app keeps what it removed for
    undo (restore), also offline."""
    with tx(immediate=True) as c:
        service.once(c, b.change_id, lambda: service.clear_checked(c, [(i.name, i.unit) for i in b.items]))
    return {"ok": True}


@router.delete("/api/shopping/checked")
def clear_checked():
    """Every checked item: what an app of the version before still sends, or has queued offline."""
    with tx(immediate=True) as c:
        service.clear_checked(c)
    return {"ok": True}


@router.delete("/api/shopping")
def clear_list():
    """Empty the whole list: recipes and all items. Answers what was removed, for undo (restore)."""
    with tx(immediate=True) as c:
        return {"ok": True, **service.clear_all(c)}


@router.post("/api/shopping/check")
def check_by_key(b: CheckByKeyIn):
    """Used by the frontend's offline queue (decision 0010). Case-insensitive name match,
    exact unit match; updating nothing is not an error (item may be gone meanwhile)."""
    with tx(immediate=True) as c:
        return service.once(c, b.change_id, lambda: {"updated": service.check_by_key(c, b.name, b.unit, b.checked)})
