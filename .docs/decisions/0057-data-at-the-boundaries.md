# 0057: Data at the boundaries

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0034](0034-products-and-ingredient-nutrition.md) (Open Food Facts), [0042](0042-tracker-essensplaner-link.md) (the link between the add-ons), [0049](0049-module-split-and-shared-files.md) (shared files), [0050](0050-claude-limits.md) (the shared Claude module), the review of 2026-12-20 (MP-3, TEST-4, ARCH-4, TEST-3, NT-6, NT-7, NT-8)

## Context

Requests from the browser go through Pydantic models. Data from elsewhere did not:

- Open Food Facts answers, Claude's readings of photos and estimates, and what the two add-ons send each other went straight into drafts, sums and lists.
- A name that is a number, a list instead of an object, a value as a string or a 5000-character name ended in a 500 or in wrong sums.
- The tests only used well-formed answers.

Three smaller gaps were found in the same review:

- After the products moved to the Ernährungstagebuch, the Essensplaner's backup still read its own (by then unused) product table. A backup made after the move had no products and no links.
- The tracker accepted an Essensplaner recipe in grams, and silently counted 150 g as 1.5 portions.
- When a product changed, recipe items kept their old grams.
- Every picture went to Claude as `image/jpeg`. The API's errors reached the UI in English.

## Decision

- **Outside input is checked where it enters, by one function per boundary.** Each function:
  - cuts texts to the models' 200 characters;
  - turns numbers through `off.number` (strings with a comma are read, out-of-range values become `None`);
  - drops broken list items;
  - returns `None` for something unusable.

  The functions:
  - `off.off_draft` (Open Food Facts), with `off.text` and `off.url` (http(s) only).
  - `off.photo_draft` (the model's reading of package photos; it used to be the same code in both add-ons' routes).
  - The tracker's `llm.food_draft` (estimates).
  - The Essensplaner's `tracker_bridge.checked_product` (the tracker's products).
  - The tracker's `planner.planner_out` (the Essensplaner's recipes).
- **Lists drop what is unusable; a single item that is unusable is a German 502.** Examples: "Das Ernährungstagebuch hat ein unbrauchbares Produkt geschickt." and "Der Essensplaner hat ein unbrauchbares Rezept geschickt." An answer that isn't JSON is a 502 too. A draft the tracker's `ProductIn` still refuses is a 502, not a 500.
- **Backups follow the products (MP-3):**
  - After the move, the export reads the products from the tracker, with their links and pictures.
  - The restore sends them to the tracker's import (batches of 20; the same EAN means the same product there) before its transaction, and writes the links to the returned ids.
  - If the tracker refuses, nothing is restored.
- **Essensplaner recipes only in portions (NT-6):** another unit is a 400.
- **Recipe items follow the product's weights (NT-7):**
  - On a product update, items in piece, package or portion are weighed again.
  - An item whose portion is gone keeps its grams, as an amount in g.
- **Pictures by their bytes, Claude's errors in German (NT-8):**
  - `claude.image_block` reads the type from the first bytes (JPEG, PNG, GIF, WebP) and refuses anything else in German.
  - `claude.german_error` maps the SDK's errors: key, permission, model, quota, refused request, timeout, connection, other HTTP status.
  - Both are in the shared `claude.py`.
- **Tests with broken shapes:**
  - The shared `tests/test_off.py` covers Open Food Facts and photo readings.
  - `test_tracker.py` and the tracker's `test_planner.py` cover the add-ons' answers to each other.
  - `test_products.py` covers estimates and `test_claude.py` covers pictures and API errors.
  - Each test asserts either a repair or a German refusal.

## Consequences

- A broken product or recipe from the other add-on disappears from a list, and the log names it; it doesn't break the list.
- Restoring a backup needs the Ernährungstagebuch running once the products moved there, as every product change does.
- The app still sends JPEG only (photos.js re-encodes). The type detection matters for other clients and keeps the API's English out of the UI.
