# BUG-085 — Moving products over or restoring a backup can fail when the same product is saved at that moment

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-070; not reproduced; checked in the code by the session)
- **Test cases:** none yet

## What happens
`product_here()` looks for the product in one transaction and inserts it in another, with the picture prepared in between. If the same EAN is saved in that time, the insert is refused with 409; the retry without the photo meets the same 409, and the whole move or restore request fails. A product without EAN is saved twice instead.

## Steps to reproduce
Call `POST api/link/products/import` with a new EAN and an own photo, and insert that EAN between the check and the insert (e.g. through a stubbed `jpeg_of`).

## Expected
The product that is already there is used, as the docstring of `product_here` says.

## Cause
`nutrition_tracker/app/catalog.py`, `product_here`: `same_product` in its own `tx()`, then `insert_product(b)`. Called from `app/routes/link.py` (`import_products`) and `app/backup.py` (`restore`).

**Correction (found while fixing it):** only the move (`import_products`) had the bug. `POST api/backup` already runs in `tx(immediate=True)`, so nobody can save a product between the check and the insert there.

## Fix idea
Prepare the picture first, then `same_product` and `write_product` in one `tx(immediate=True)`, as `save_off_product` does since [BUG-070](BUG-070-parallel-off-save-same-ean-500.md). Check first how this nests: `restore()` calls `product_here` while it holds a connection of its own. A test as in the steps. Release: Ernährungstagebuch patch.
