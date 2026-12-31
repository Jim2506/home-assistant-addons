# BUG-152 — An Essensplaner backup made while the Ernährungstagebuch is stopped holds old products and doesn't say so

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-117, reading X-BAK-013)
- **Test cases:** X-BAK-013 describes today's behaviour

## What happens
Once the products have moved to the Ernährungstagebuch, „Datei sichern“ with the Ernährungstagebuch stopped writes the Essensplaner's own product table into the file. That table still has the state from the day of the move: products added or changed since then, and their links to ingredients, are missing. Nothing says so.

## Steps to reproduce
1. Run both add-ons and let the products move.
2. Add a product and link it to an ingredient.
3. Stop the Ernährungstagebuch and wait 60 s.
4. Tap „Datei sichern“ in the Essensplaner and look at `products` in the file.

## Expected
The file is never silently incomplete.

## Cause
`export_data()` in `meal_planner/app/backup.py` takes `tracker_products_out() if in_tracker() else local_products_out()`. `in_tracker()` is false while the Ernährungstagebuch is stopped, and `settings.products_moved` isn't looked at. `move_products()` leaves the old rows in place.

Within the first 60 s after stopping, the download already fails with 424 (X-BAK-013), and a restore is refused in the same state (BUG-030, decision [0091](../.docs/decisions/0091-restore-needs-the-tracker-after-the-move.md)).

## Decision by the user (2026-12-31)
"Refuse the backup": option 1. While the Ernährungstagebuch is installed but stopped (or can't be reached), „Datei sichern“ is refused with 424 and a German message, as the restore is. When the Ernährungstagebuch isn't installed at all, the backup still works with the Essensplaner's own products.

## Fix idea
Options, a decision by the user, as `DOCS.md` says the Essensplaner uses its own products again while the Ernährungstagebuch is stopped:

1. Refuse the download with 424 and a German message, as the restore does (recommended: consistent with 0091). Someone who removed the Ernährungstagebuch for good could then no longer make a backup, so tell "stopped" from "not installed" or offer the download without products.
2. Make the backup, but say in the app that the current products are missing.

API test in `tests/test_tracker.py`; adjust X-BAK-013, `DOCS.md` and add a decision record. Release: Essensplaner patch.
