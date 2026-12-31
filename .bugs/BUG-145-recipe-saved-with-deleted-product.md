# BUG-145 — A recipe saved while one of its products is deleted keeps pointing to the deleted product

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-144)
- **Test cases:** none yet

## What happens
`POST api/recipes` answers 200 and stores an item whose `product_id` no longer exists. By the code, a product changed in between leaves the recipe with the old values, and one that loses its kcal gets past the check of BUG-036. `PUT api/recipes/{id}` has the same gap.

## Steps to reproduce
Delete the product right after `item_rows` has run (wrap `routes.recipes.item_rows`).

## Expected
404 „Produkt nicht gefunden“, or the product's current values.

## Cause
`create_recipe` and `update_recipe` in `nutrition_tracker/app/routes/recipes.py` call `item_rows` (`nutrition_tracker/app/recipes.py`), which reads the products, before their transaction.

## Fix idea
Call `item_rows`, and in `update_recipe` the read of the old items, inside `tx(immediate=True)`; the photo stays outside. API tests. Release: Ernährungstagebuch patch.
