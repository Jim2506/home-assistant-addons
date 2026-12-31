# BUG-185 — „Was brauchst du?“ opened while „Anderes Rezept“ runs keeps the old recipe's ingredients

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (read in the code, not reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-140)
- **Test cases:** none yet

## What happens
The new recipe goes on the shopping list with the choice made for the old one, so e.g. its pantry staples are bought too.

## Steps to reproduce
1. On a slow connection, ⋮ of a planned meal → „Anderes Rezept“ → „Abbrechen“.
2. Tap „Einkaufsliste“ on the same card before the swap answers.
3. Tap „Auf die Liste“ once the swap has answered.

## Expected
The choice is for the new recipe.

## Cause
`on('toggleCart')` in `meal_planner/app/static/js/views/planner.js` sends `excluded` from the old recipe's sheet with the entry's `plan_id`.

## Fix idea
Compare the entry's recipe before saving, and open the sheet again if it changed, as [BUG-140](BUG-140-meal-sheet-reopens-after-swap.md) does for ⋮. UI test. Release: Essensplaner patch.
