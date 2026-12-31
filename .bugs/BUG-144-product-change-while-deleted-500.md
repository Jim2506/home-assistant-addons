# BUG-144 — Changing a product that someone deletes at the same moment ends in a server error

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-120)
- **Test cases:** none yet

## What happens
`PUT api/products/{id}` answers 500 (`IndexError: list index out of range`). The moment can last seconds, as the picture is downloaded in between.

## Steps to reproduce
Delete the product while the PUT downloads its picture (wrap `routes.products.jpeg_of`).

## Expected
404 „Produkt nicht gefunden“.

## Cause
`update_product` in `nutrition_tracker/app/routes/products.py` reads the product before the transaction. Inside it the UPDATE matches no row, and `recipes_follow` (`nutrition_tracker/app/catalog.py`) reads row `[0]`. The value for the kcal check is old in the same way.

## Fix idea
Read the product again inside `tx(immediate=True)` and use that row for the 404 and the kcal check. By the code, the Essensplaner's `update_product` answers 404 but can leave a picture file behind; the same change fixes that. An API test. Release: Ernährungstagebuch patch (both if the Essensplaner changes).
