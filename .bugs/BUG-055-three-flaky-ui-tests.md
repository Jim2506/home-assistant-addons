# BUG-055 — Three UI tests fail now and then in full runs

- **Add-on:** both (tests)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.43.1 / Ernährungstagebuch 0.16.1 (/bugfix, 2026-12-28: three tests fixed, two of them real app races; the two not reproduced are split into BUG-072)
- **Found:** 2026-12-23, during `/bugfix` (listed under "Also" in BUG-052, whose fix covers only the tidy test)
- **Test cases:** MP-SHOP-023, X-UI-011; NT-PROD-002, NT-OFF-025; NT-OFF (parked barcodes)

## What happens
These browser tests fail now and then in a full `pytest -m ui` run and pass when run alone or in the next run. They make a red run look like a regression and cost a rerun each time:

- `meal_planner/tests/test_ui.py::test_offline_changes_are_queued_and_synced`: failed in about half of the runs on 2026-12-22/23 (3 of 6 before and after the first `/bugfix` waves), also in the release run of 0.42.5; passed in the last several full runs. On 2026-12-23 (after wave 3 of the second `/bugfix`) it failed in the full UI run and once more when run alone, then passed 3 times alone: it is not only a matter of load.
- `nutrition_tracker/tests/test_ui.py::test_fresh_data_doesnt_take_the_filter_away_while_typing`: failed in several full runs on 2026-12-23 (e.g. after wave 4 of the first `/bugfix`), passed in most.
- `nutrition_tracker/tests/test_ui.py::test_a_parked_barcode_waits_while_open_food_facts_is_busy_or_failing`: failed once in a full run while other suites ran in parallel (BUG-043's fixer), passed alone twice and in the following full runs.

Seen during `/bugfix` on 2026-12-28 (verifiers running full suites while other agents ran in parallel):

- `nutrition_tracker/tests/test_ui.py::test_fresh_data_doesnt_take_the_filter_away_while_typing` failed again in two full runs and passed on rerun. Likely cause: a fixed `wait_for_timeout(600)` after the `visibilitychange`-triggered sync (around `tests/test_ui.py:1329`), followed by the focus and value checks.
- `nutrition_tracker/tests/test_ui.py::test_a_refused_move_keeps_the_old_day` failed once in a `-m ui -k "copy or move"` run, passed twice since. Possibly the server state is read (`local.get`, around `tests/test_ui.py:690`) as soon as the toast shows, while a queued or retried change is still in flight. Unconfirmed.
- `meal_planner/tests/test_ui.py::test_plan_cart_toggle_and_shopping_list` failed once in a slow subset run (a Playwright error, message cut off), passed six times after.

The failing step of each was not captured.

## Steps to reproduce
1. Run `python -m pytest -q -m ui` in `meal_planner/` and in `nutrition_tracker/` several times, ideally with load on the machine (both suites in parallel).
2. Note which assertion fails (`-x --tb=long`, or `--count` with pytest-repeat if available).

## Expected
Each test passes in every run, or fails only for a real bug.

## Cause
Not analysed. All three involve timing: the offline queue and its sync, a background refresh racing typed input (the poll/`updated()` redraw), and the parked-barcode retry around Open Food Facts answers (429/5xx since BUG-018). The likely pattern is the one BUG-052 found for the tidy test: an assertion with a short timeout that races a background step, or a state the app reaches before the test expects it.

A likely test-side cause (found 2026-12-23 by the fixer of BUG-056): with Playwright's sync API, route handlers only run while Python is inside a Playwright call. A test that does `page.route(..., abort)`, acts, then `page.unroute()` right after a check that passes at once (e.g. an optimistic `.pending` row) can release the blocked request instead of aborting it, so it reaches the server. Waiting for the abort (`page.expect_event("requestfailed", ...)`) before `unroute` avoids it; check the three tests for this pattern first.

## Fix idea
- Capture the failure: run each test in a loop (`for i in $(seq 20); do pytest -q -m ui -x tests/test_ui.py::<name> || break; done`, under load) with `--tb=long`, and keep a Playwright trace (`context.tracing`) of a failing run.
- Fix the race in the app if it is one a user can meet (as BUG-052 did); otherwise make the test wait for the state it needs instead of a fixed timeout.
- One file per test once a cause is known is fine; then mark this one fixed or split.
- Release: none for test-only changes; a patch bump of the add-on if app code changes.
