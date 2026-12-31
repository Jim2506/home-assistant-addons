# BUG-136 — A double tap on „N mehr kochen“ adds the missing portions twice

- **Add-on:** Essensplaner
- **Severity:** medium (wrong amounts, no undo)
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-097)
- **Test cases:** none yet

## What happens
Two taps in a row send two `POST api/plan/{id}/more`, and each adds the missing portions to what is there. If the cook day is on the shopping list, its portions there are raised twice too (from `cook_more` in `meal_planner/app/plan.py`, not tried).

## Steps to reproduce
1. Household 4; plan a recipe with 2 portions.
2. Tap „2 Portionen fehlen“, then double tap „2 mehr kochen“.
3. The meal has 6 portions.

## Expected
4 portions.

## Cause
`meal_planner/app/static/js/views/planner.js`, `on('cookMore')` doesn't run through `once()`, as `on('deletePlan')` did in [BUG-097](BUG-097-double-tap-remove-breaks-cook-day-undo.md).

## Fix idea
Wrap the handler in `once(el, …)`. UI test: two taps with a held request send one, and the portions are right. Release: Essensplaner patch.
