# BUG-220 — Products added in the Essensplaner while the Ernährungstagebuch is stopped disappear once it runs again

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-152)
- **Test cases:** none

## What happens
After the move, a product created or changed in the Essensplaner while the Ernährungstagebuch is stopped goes into the Essensplaner's own tables, and so do its links to ingredients. Once the Ernährungstagebuch runs again, the app reads only the products there, and the move never runs a second time. The product and its link are gone from view, without a message.

## Steps to reproduce
1. Run both add-ons and let the products move.
2. Stop the Ernährungstagebuch and wait 60 s.
3. Add a product in the Essensplaner and link it to an ingredient.
4. Start the Ernährungstagebuch, wait 30 s and open „Produkte und Nährwerte“.

## Expected
The product and its link are still there, or adding it is refused with a message.

## Cause
`create_product`, `update_product`, `delete_product` and the link route in `meal_planner/app/routes/products.py` fall back to the own tables when `in_tracker()` is false. `move_products()` in `meal_planner/app/tracker_bridge.py` returns at once when `products_moved` is set.

## Decision by the user (2026-12-31)
"Refuse with a message": option 1. While the Ernährungstagebuch is installed but stopped, adding, changing, deleting and linking a product is refused with a message that says to start it. Looking at products still works. If the Ernährungstagebuch isn't installed at all, everything works as before.

## Fix idea
Options, a decision by the user, as `DOCS.md` says the Essensplaner uses its own products again while the Ernährungstagebuch is stopped:

1. Refuse product changes with 424 while it is installed but stopped (recommended: consistent with decisions 0091 and 0104; `state.tracker.absent()` tells "stopped" from "not installed"). Reading stays as it is.
2. Move products added or changed later as well, once it runs again. Needs a way to tell which ones are new, and rules for a product changed on both sides.

API tests in `tests/test_tracker.py`. Release: Essensplaner patch.
