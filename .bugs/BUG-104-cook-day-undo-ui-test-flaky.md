# BUG-104 — The UI test of undoing the removal of a cook day failed once under load

- **Add-on:** Essensplaner (tests)
- **Severity:** low
- **Status:** open (failure seen once; cause not proven)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-082: failed once in a full `-m ui` run while other suites ran in parallel, then passed 12 of 12 alone)
- **Test cases:** none yet

## What happens
`meal_planner/tests/test_ui.py::test_undoing_the_removal_of_a_cook_day_relinks_its_leftovers` failed after the tap on „Rückgängig“:

```
pg.click("#toast >> text=Rückgängig")
expect(meals).to_have_count(3)
AssertionError: Locator expected to have count '3'
Actual value: 2
Expect "to_have_count" locator(".card.meal") with timeout 5000ms
  3 × locator resolved to 2 elements
```

## Steps to reproduce
From `meal_planner/`, several full `python -m pytest -q -m ui --tb=long` runs in parallel. Not reproduced alone.

## Expected
The test passes every time.

## Cause
Not proven. The undo in `on('deletePlan', …)` (`meal_planner/app/static/js/views/planner.js`) sends several requests one after another (the meal, one per leftover day, the shopping list) and only then draws the page again, which can take more than 5 s on a loaded machine. Playwright looked only 3 times in those 5 s, which also points to a stall. A lost tap or a failed request is not ruled out.

## Fix idea
Log the undo's requests in a failing run first. If it is only slow, wait for the last request's answer (or give this `expect` more time). If a request failed or the tap was lost, it is an app bug: fix it with its own test. Release: none for a test-only change.
