# BUG-084 — Two picks of the same BLS food at once save it twice

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-070; not reproduced; checked in the code by the session)
- **Test cases:** none yet

## What happens
`POST api/products/bls` looks for the food, inserts it and sets its `bls_code` in three separate transactions. Two requests at once can both find nothing and both insert: the shared product list then has the food twice. The window is only milliseconds.

## Steps to reproduce
Send two `POST api/products/bls {"code": "<code not saved yet>"}` in parallel, holding both after the check (e.g. a barrier in a stubbed `insert_product`).

## Expected
Both answer with the same product, and it is saved once.

## Cause
`nutrition_tracker/app/routes/products.py`, `save_bls_product`: a `SELECT`, then `insert_product(...)`, then `UPDATE products SET bls_code=?`. No unique constraint covers `bls_code`, or the name of a product without EAN.

## Fix idea
Check, insert and `bls_code` in one `tx(immediate=True)`, as `save_off_product` does since [BUG-070](BUG-070-parallel-off-save-same-ean-500.md). An API test with two parallel requests. Release: Ernährungstagebuch patch.
