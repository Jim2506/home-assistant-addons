# BUG-070 — Two saves of the same Open Food Facts product at once end in a server error

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-28, during `/bugfix` (the fixer of BUG-057 saw it in a test run; checked in the code by the session)
- **Test cases:** none yet

## What happens
`POST api/products/off` checks whether a product with the EAN exists, then asks Open Food Facts (seconds), then inserts. Two requests for the same new EAN at the same time (two phones or tabs resolving the same parked barcode, or picking the same search hit) both pass the check; the second insert fails with `sqlite3.IntegrityError: UNIQUE constraint failed: products.ean`, a 500 for that client. Its parked barcode then counts a failed try instead of getting the product.

## Steps to reproduce
Send two `POST api/products/off {"ean": "<new EAN>"}` in parallel (e.g. a test with a slow stubbed `products.lookup_off`): one answers 200, the other 500.

## Expected
Both answer with the same product.

## Cause
`nutrition_tracker/app/routes/products.py:74-92`:
```python
if own := q("SELECT id FROM products WHERE ean=?", b.ean):
    return get_product(own[0]["id"], me)
draft = products.lookup_off(b.ean)
...
return get_product(insert_product(product), me)
```
Check and insert are not one step, and the Open Food Facts call sits between them.

## Fix idea
Catch the `IntegrityError` on the EAN in `insert_product` (or here) and return the product that now has this EAN; or insert with `ON CONFLICT(ean) DO NOTHING` and read the row back. An API test in `tests/test_api.py` that makes the second insert meet an existing EAN (insert one between the check and the insert via the stubbed lookup). Release: Ernährungstagebuch patch.
