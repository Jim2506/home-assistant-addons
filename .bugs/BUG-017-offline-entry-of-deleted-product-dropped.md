# BUG-017 — Offline entry is dropped when its product was deleted on another device before the sync

- **Add-on:** Ernährungstagebuch
- **Severity:** high
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-OFF-020 (in .tests/ernaehrungstagebuch/09-offline.md)

## What happens
Food entered offline from a product is queued. If someone deletes that product on another device before the phone is back online, the server refuses the entry with 404 „Produkt nicht gefunden“, the entry disappears from the diary and only the toast „Nicht gespeichert: Produkt nicht gefunden“ remains for 8 s. The phone had all the values. DOCS promise that a deleted product's values stay in existing entries; this entry just wasn't on the server yet. The same happens to an offline amount change of an existing entry of that product, and to entries of an own recipe deleted meanwhile.

## Steps to reproduce
1. Phone offline; enter 50 g „Test-Müsli“.
2. Device B (online): Profil → Produkte und Nährwerte → delete „Test-Müsli“.
3. Phone back online.

## Expected
The entry is stored with the values the phone computed (like an entry whose product was deleted later: name and values kept, no product link).

## Cause
- `nutrition_tracker/app/diary.py:89-91` — for a new entry (no `old`), `entry_values` loads the product: `p = get_product(b.product_id)`; `nutrition_tracker/app/catalog.py:52-55` raises `HTTPException(404, "Produkt nicht gefunden")`. For an existing entry, `routes/products.py:182` already set its `product_id` to NULL, so `same` (`diary.py:80`) is false and the product is loaded again → 404.
- `nutrition_tracker/app/static/js/store.js:324-329` — 404 is in `REFUSED` (`shared/app/static/js/api.js:18`), so `flush()` drops the change: `rejectedFn(op, e)`; the effect (the entry shown on the phone) vanishes.

## Decision by the user (2026-12-23)
Server fallback values: the entry carries the values the phone has (name, brand, basis); when the product or recipe is gone, the server stores the entry with those values and `product_id = None`, like entries of deleted products today. This overrides the options in "Fix idea".

## Fix idea
- Server: let `EntryIn` carry an optional fallback (`name`, `brand`, `basis` as the phone has it; the phone already builds it in `entryOf`, `store.js:258-272`). When the product or recipe is gone, `entry_values` uses the fallback like the "copy of values" path for deleted products (`diary.py:69-71`), with `product_id=None`. Validate the fallback basis (ranges as `BasisIn`/backup models).
- Or client: on a 404 for `PUT entries/{id}` with a `product_id`, re-queue it once as a quick entry with the values from the effect (`name`, `kcal`, macros), and tell the user „… ohne Produkt gespeichert“.
- Tests: `nutrition_tracker/tests/test_api.py` (entry of a deleted product with fallback basis is stored with the copied values); `nutrition_tracker/tests/test_ui.py` (offline entry, product deleted via API, back online → entry stays).
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry; update `.docs/architecture.md` if `EntryIn` changes.
