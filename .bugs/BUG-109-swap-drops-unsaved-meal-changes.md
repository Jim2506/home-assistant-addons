# BUG-109 — „Anderes Rezept“ drops unsaved changes in the ⋮ dialog of a meal

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, while writing the tests of feature 0008; reproduced in Edge on the code of commit `4616df0`
- **Test cases:** none yet

## What happens
After „Anderes Rezept“ the dialog is drawn again from the saved entry. Portions, slot, day and freezer marks changed but not saved yet are gone without a word.

## Steps to reproduce
1. Planer → ⋮ of a planned recipe.
2. „Portionen“ 5, „Mahlzeit“ „Mittag“, then „Anderes Rezept“.
3. The dialog shows the old portions and „Egal“ again.

## Expected
What was typed and chosen stays (the freezer marks belong to the old recipe's ingredients and may go).

## Cause
`meal_planner/app/static/js/views/planner.js:246-257`: `on('swapMeal')` ends with `await render(); return mealMenu(p.id);`, which fills the fields from the stored entry.

## Fix idea
- Read the current values of the fields before the swap and put them into the redrawn dialog. Feature [0008](../.features/0008-move-meal-day-tiles/) changes the day field of this dialog, so fix it after that.
- Tests: `tests/test_ui.py`, portions, slot and day survive „Anderes Rezept“.
- Release: Essensplaner.
