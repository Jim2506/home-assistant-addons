# 0084: Code health: more shared backend files, services below the routes, singletons in state.py, one number parser

- **Status:** accepted
- **Date:** 2026-12-22
- **Context of:** [0049](0049-module-split-and-shared-files.md) (module split, shared files), [0063](0063-internals.md) (internals), review [2026-12-22](../../.review/2026-12-22-review.md) ARCH-1, ARCH-3, ARCH-4, ARCH-5, FE-16

## Context

- **Backend code was copied between the add-ons outside the shared-file list (ARCH-1):**
  - the product picture download with its SSRF and size guard (0044), saving a product row, the duplicate-EAN check;
  - `ProductIn`/`PortionIn`, the wire format of the shared `product-form.js`;
  - `german_validation_error` in both `main.py`;
  - the sensor publisher loop in both `ha_sensors.py`.
  A security fix in one copy would have missed the other; nothing checked that they stayed the same.
- **Routes held business rules and SQL (ARCH-3):** meal prep splits, copying and moving plan entries, the shopping list's changes, collections, merging ingredients, the tracker's bulk diary changes, recipes following a changed product, both backup restores.
- **Singletons were created as an import side effect (ARCH-4):** `jobs.py`, `batches.py`, `tidy.py` and `tracker_bridge.py` set `state.X` when imported; `main.py` imported them only for that. The names differed: `state.TRACKER`, `state.todo` in the Essensplaner, `state.PLANNER`, `state.SENSORS` in the tracker.
- **Rules kept twice across languages (ARCH-5):** grams per tablespoon in Python and in `units.js`; units on both sides of the tracker.
- **German numbers were parsed about eight times (FE-16)**, all with `.replace(',', '.')`: "1.500" was read as 1.5.

## Decision

- **Two new shared files, one shared class (ARCH-1).** Byte-identical in both add-ons, listed in `tests/test_shared.py`:
  - `app/product_data.py`: `ProductIn`, `PortionIn` (and the `Text`, `RequiredText`, `Per100` field types), `PRODUCT_COLUMNS`, the pictures (`photo_bytes`, `jpeg_of`, `off_image` with `IMAGE_HOSTS`, `store_product_image`) and the rows (`product_values`, `duplicate_ean`, `same_product`, `insert_product_row`, `write_product`). The add-ons' `models.py` import the two models from it.
  - `app/validation.py`: `german_validation_errors(app, FIELD_LABELS)` registers the German 422 handler; each add-on keeps its own `FIELD_LABELS`.
  - `ha_states.Publisher`: the loop both sensor classes run in (publish after `changed()`, on a new day, every 10 minutes, when HA lost the states; a failure is tried again at the next check). `PlanSensors` and `PersonSensors` add only their own `due()` reasons and `publish()`.
  - Shared tests: `tests/test_product_data.py` (new) and the publisher in `tests/test_ha_states.py`.
  - **Where the copies had drifted:** the tracker's split of the photo check into `photo_bytes` is kept, so the backups of both add-ons use it. The Essensplaner's backup restore used its own copy of `same_product`; both use the shared one now (an `HTTPException` from a broken picture still leaves the product without picture).
- **Routes keep validation, HTTP errors and the transaction boundary; the rules are in services (ARCH-3).** Pure refactor, the API is unchanged.
  - Essensplaner: `plan.py` (`plan_recipe` with the meal prep split, `copy_days`, `change_entry`, `cook_more`, `delete_entry`, `with_kcal`), `shopping.py` (`list_view` and the list's changes), new `recipe_collections.py` (named so it doesn't shadow the standard `collections`), `recipes.merge_ingredients`, new `backup.py` (export and restore).
  - Tracker: `diary.py` (`save_entry`, `bulk_change`), `catalog.recipes_follow_product`, new `backup.py`.
  - Services may raise `HTTPException` with a German detail, as `catalog.py` and `product_data.py` already did; a separate error type would only be translated back in every route.
- **All singletons are built in `state.py` (ARCH-4).** `state.build()`, called once by `app.main`, makes the background services (`import_jobs`, `facts_filler`, `tidier`, `batches`, `tracker_products`); `state.services()` gives fresh ones, which `tests/conftest.py` sets per test. One naming style: lower case, the partner add-on by its role (`state.tracker`, `state.planner`, `state.sensors`). `config.py` imports normally: the key and model are read from the environment at call time, so the import order never mattered.
- **Tests compare the rules kept twice (ARCH-5).**
  - `GRAMS_PER_EL` against `units.js` (the test was already there, `test_grams_per_spoon_table_matches_the_frontend`); new: every unit of the importer's list has a way to grams.
  - The tracker's `store.js` `unitGrams` against `products.unit_grams` for every unit an entry can have.
  - The shared `recipe-form.js` translates no units: each app passes its own `[value, label]` list (the Essensplaner's from `api/meta`, the server's list). So there is nothing there to compare; the finding's second half is covered by the `unitGrams` test instead.
- **One `decimal()` in the shared `format.js` (FE-16).** "1,5" and "1.5" are 1.5; a "." before exactly three digits, after a first group of one to three digits without a leading 0, separates thousands ("1.500" → 1500, "12.345,6" → 12345.6); "0.500" stays 0.5. `parseAmount` is `decimal` plus fractions ("1/2"). Every number field of both apps uses it; `recipe-form.js` re-exports it for the views that imported it from there.
- **Not done here:** ARCH-2 (a `shared/` source folder with a sync script) is a separate decision; FE-17 (shared frontend code) waits for the UI unification.

## Consequences

- 19 files (10 Python modules, 9 frontend files) and 9 tests are shared now; a change to them means copying and bumping both versions, as before.
- A security fix to the picture download or the EAN check reaches both add-ons, and `test_shared.py` fails if it doesn't.
- Service functions take the connection (`c`) and can be called inside one transaction; routes stay short.
- "1.500 g" typed anywhere is 1500 g. A typed "1.500" meant as 1.5 (an English decimal with trailing zeros) now becomes 1500: unusual in German input, and the amount shows at once.
