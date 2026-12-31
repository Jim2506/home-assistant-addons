# BUG-221 — Saving a product that was deleted elsewhere can overwrite a different product

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (reproduced through the API)
- **Found:** 2026-12-31, while writing the tests of feature 0007 (feature-qa)
- **Test cases:** none

## What happens
SQLite gives the id of the deleted newest product to the next one. A product form still open on the deleted product then saves over the new one: 200 instead of 404. Only the Essensplaner's own products are affected; those in the Ernährungstagebuch have ids that are never reused.

## Steps to reproduce
1. `POST api/products` Quark: id 1.
2. `DELETE api/products/1`.
3. `POST api/products` Skyr: id 1 again.
4. `PUT api/products/1` with Magerquark answers 200, and Skyr has become Magerquark.

## Expected
Ids are never given twice, as decision [0045](../.docs/decisions/0045-data-integrity.md) says, and the `PUT` answers 404 „Produkt nicht gefunden“.

## Cause
`products` in `meal_planner/app/schema.py` is created with `id INTEGER PRIMARY KEY` and no `AUTOINCREMENT`; the migration step "plan, recipes: AUTOINCREMENT" covers only those two tables.

## Fix idea
A new migration step `autoincrement(c, "products")` with a test in `tests/test_migrations.py`, as the Ernährungstagebuch already has. It also keeps a late picture of a deleted product (feature [0007](../.features/0007-faster-off-pick/)) off the next one. Release: Essensplaner patch.
