# BUG-143 — Changes that read first and then write can collide with another change at the same moment

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code; three of them reproduced with parallel requests)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-120, by tracing every plain `tx()`)
- **Test cases:** none yet

## What happens
Two people (or a person and a background job) change something in the same milliseconds: one gets a server error, or its change silently overwrites the other. Reproduced:

- `meal_planner/app/routes/shopping.py`, `add_list_range`: two „Woche auf die Einkaufsliste“ at once end in a 500 (`UNIQUE constraint failed: shopping_recipes.plan_id`).
- `meal_planner/app/routes/collections.py`, `rename_collection`: two renames to the same name at once end in a 500 instead of the 409 „… gibt es schon“.
- `meal_planner/app/routes/collections.py`, `merge_ingredients`: a recipe edit saved in between is overwritten.

The same pattern, from the code only: `delete_collection` (`routes/collections.py`); `update_recipe` (`routes/recipes.py`: `also_in`, ingredient renames); `add_plan`, `copy_plan`, `update_plan`, `cook_more`, `del_plan` (`routes/plan.py`); `set_list_servings`, `del_list_recipe`, `clear_list` (`routes/shopping.py`); `TodoStore.add` (`shopping.py`); `link_product` (`routes/products.py`); `mark_not_duplicate` (`duplicates.py`).

## Steps to reproduce
Hold two requests after their read (a barrier in `shopping.excluded_json` or `recipe_collections.refuse_taken`), or write between read and write (after `recipes.recipe_ingredients`).

## Expected
One waits for the other, then is saved, skipped or refused in German.

## Cause
These blocks open a plain `tx()`, in which reading takes no write lock, as in [BUG-120](BUG-120-body-value-save-database-locked.md) and [BUG-092](BUG-092-parallel-manual-product-save-same-ean-500.md).

## Fix idea
`tx(immediate=True)` in these blocks, with the read inside. API tests for the three reproduced ones. No outside request (Open Food Facts, Claude, the other add-on) may run while the lock is held. Release: Essensplaner patch.
