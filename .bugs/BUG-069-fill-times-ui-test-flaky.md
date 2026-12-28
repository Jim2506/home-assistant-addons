# BUG-069 — The UI test of filling times and nutrition for all recipes failed once

- **Add-on:** Essensplaner (tests)
- **Severity:** low
- **Status:** open (failure seen once; failing step not captured)
- **Found:** 2026-12-28, while implementing feature 0002: failed once in `pytest -m ui -k fill`, passed three times alone right after and in the following full `-m ui` run; it also passed on the branch without the feature's change
- **Test cases:** none yet

## What happens
`meal_planner/tests/test_ui.py::test_fill_times_and_nutrition_for_all_recipes` (`tests/test_ui.py:1686`) failed once with an assertion error; the failing line was not captured.

## Steps to reproduce
From `meal_planner/`: `for i in $(seq 20); do python -m pytest -q -m ui -x --tb=long -k test_fill_times_and_nutrition_for_all_recipes || break; done`, ideally with load on the machine.

## Expected
The test passes every time.

## Cause
Not analysed. Candidates in the test: fixed waits before a reload (`pg.wait_for_timeout(300)` "the dialog's history entry goes first", then `pg.wait_for_timeout(500)` before `expect(dot).to_be_hidden()`, `tests/test_ui.py:1711-1714`), which race the history step and the hint's "seen" state being stored; and the toast check after „Jetzt“ with a 10 s timeout.

## Fix idea
Capture the failing line first (the loop above). Then wait for the state the test needs instead of a fixed time (e.g. for the dialog's history entry to be gone, or for the stored "seen" state), as for BUG-055. If the „seen“ state can really be lost on a quick reload, that is an app bug: fix it with a test and a patch bump of the Essensplaner. Could be merged into BUG-055 once that one is done.
