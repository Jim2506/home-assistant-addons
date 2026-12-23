# BUG-020 — „Eintragen“ of a product without kcal is accepted by the form, then refused and removed

- **Add-on:** Ernährungstagebuch
- **Severity:** medium
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-ADD-005 (in .tests/ernaehrungstagebuch/04-adding-food.md)

## What happens
A product without kcal (e.g. saved from a draft without nutrition values) can be picked and entered: the form shows „– kcal“, „Eintragen“ closes it, shows „Brot eingetragen“ and the entry appears. Once sent, the server refuses it and the entry vanishes with „Nicht gespeichert: Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.“. Offline the entry seems saved until the phone syncs, possibly much later.

## Steps to reproduce
1. Product „Brot“ without kcal.
2. Hinzufügen → search „Brot“ (row shows „ohne kcal“) → pick → Menge 50 → **Eintragen**.

## Expected
The form says right away that kcal are missing and offers to complete the product (e.g. „Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.“ in `#fm`, with a way to open the product form); nothing is queued.

## Cause
- `nutrition_tracker/app/static/js/views/entry-form.js:219-226` — `saveEntry` checks only amount and time, then queues: `saveEntryOf(form.id, { day, time, … product_id: form.productId, … }, form.from);`. It never looks at `form.basis.kcal`.
- `nutrition_tracker/app/diary.py:92-93` refuses it: `if basis.get("kcal") is None: raise HTTPException(400, f"Für „{name}“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")` (asserted by `tests/test_api.py::test_product_without_kcal_cannot_be_entered`, so the server side is intended).
- 400 is final (`shared/app/static/js/api.js:18`), so `store.js` `flush()` drops the entry (`store.js:329`).

## Fix idea
- In `saveEntry` (and in the amount form, `showValues`), if `form.basis.kcal == null` show the server's text in `#fm` and don't queue; disable „Eintragen“ and offer „Produkt bearbeiten“. Same check for the item list in `entry-form.js` (`enterShownItems`/recipe items) where items without kcal are entered.
- Tests: `nutrition_tracker/tests/test_ui.py` — picking a product without kcal shows the message and sends no `PUT api/entries/…`.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
