# BUG-110 — A double tap on „Anderes Rezept“ swaps twice

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, while writing the tests of feature 0008; reproduced in Edge on the code of commit `4616df0`
- **Test cases:** none yet

## What happens
Two swaps go out with the same list of recipes to skip, so a suggestion can pass without the user seeing it.

## Steps to reproduce
1. Planer → ⋮ of a planned recipe, slow network.
2. Double tap „Anderes Rezept“: two `POST api/plan/{id}/swap` are sent.

## Expected
One swap per tap, with the busy state of decision 0098 while it runs.

## Cause
`meal_planner/app/static/js/views/planner.js:246`: `on('swapMeal')` doesn't run through `once()`.

## Fix idea
- Wrap the request in `once(el, …)`. [BUG-097](BUG-097-double-tap-remove-breaks-cook-day-undo.md) is the same gap in „Entfernen“; fix them together.
- Tests: `tests/test_ui.py`, two taps with a held request send one swap.
- Release: Essensplaner.
