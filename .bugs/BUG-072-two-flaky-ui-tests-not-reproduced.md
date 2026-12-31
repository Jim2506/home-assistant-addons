# BUG-072 — Two UI tests failed now and then, but couldn't be reproduced

- **Add-on:** both (tests)
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (failures seen; not reproduced)
- **Found:** split from [BUG-055](BUG-055-three-flaky-ui-tests.md) on 2026-12-28; BUG-055's fix covered the other three tests
- **Test cases:** NT-OFF (parked barcodes), MP-SHOP

## What happens
- `nutrition_tracker/tests/test_ui.py::test_a_parked_barcode_waits_while_open_food_facts_is_busy_or_failing` failed once in a full run while other suites ran in parallel (2026-12-23).
- `meal_planner/tests/test_ui.py::test_plan_cart_toggle_and_shopping_list` failed once in a slow subset run (a Playwright error, message cut off; 2026-12-28).

Neither failed in 144 / 224 loop runs under load (6 to 12 parallel processes) during BUG-055's fix.

## Steps to reproduce
Keep the `--tb=long` output of the next failing full `pytest -m ui` run.

## Expected
Each passes every time.

## Cause
Not found. Ruled out for the parked-barcode test: the Open Food Facts limit (the test replaces `lookup_off`) and extra syncs from the 15 s tick or the browser's `online` event (they only count `tries`, limit 5). Two syncs resolving the same barcode at once was a candidate; it is fixed within a page with BUG-075 (`resolveParked()` guard, merged with BUG-057), which may already cure it. Guess for the Essensplaner test: a poll redraw (e.g. Kaffee's category sorted in later, decision 0077) replacing a row between Playwright's checks and its click; `expect(.cart.on).to_have_count(0)` also passes before the planned meal is shown.

## Fix idea
When one fails again, keep the assertion and fix the race (app or test). If neither fails for a few weeks of runs, close as not reproduced. Release: none for test-only changes.

## Seen since
- 2026-12-31, Essensplaner: `test_a_removal_right_after_a_tick_can_be_undone[unlistRecipe-…]` failed once in a full run with three parts at the same time, then passed 12 of 12 repeats.
