# BUG-092 — Two manual saves of a product with the same EAN at once can end in a server error

- **Add-on:** both
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-070; not reproduced, checked in the code by the session)
- **Test cases:** none yet

## What happens
Creating a product by hand, or changing its EAN, checks the EAN and then writes. If someone else saves the same EAN in the milliseconds between, the write fails with `sqlite3.IntegrityError: UNIQUE constraint failed: products.ean`: a server error instead of the German message.

## Steps to reproduce
Send two `POST api/products` with the same new EAN in parallel, holding both after `duplicate_ean` (e.g. a barrier in a wrapped `duplicate_ean`). A `PUT` that sets that EAN has the same gap.

## Expected
One request is saved, the other gets 409 „Dieses Produkt ist schon gespeichert: …“.

## Cause
`write_product` (`shared/app/product_data.py`) runs `duplicate_ean` and then the INSERT or UPDATE, but its callers open a plain `tx()`, in which reading takes no write lock:
- Ernährungstagebuch: `insert_product` in `app/catalog.py`, `update_product` in `app/routes/products.py`
- Essensplaner: `create_product` and `update_product` in `app/routes/products.py`

## Fix idea
`tx(immediate=True)` in these four places, as in [BUG-070](BUG-070-parallel-off-save-same-ean-500.md). An API test with two parallel requests in each add-on. Release: patch of both add-ons.
