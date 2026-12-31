# BUG-140 — The ⋮ sheet of a meal opens again by itself after „Anderes Rezept“

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-110; the same before that fix)
- **Test cases:** none yet

## What happens
If the sheet is closed while the swap runs, it opens again with the new recipe. [BUG-095](BUG-095-closed-recipe-reopens-after-facts.md) is the same for a recipe.

## Steps to reproduce
1. Slow network. Planer → ⋮ of a planned recipe → „Anderes Rezept“.
2. Tap „Abbrechen“ at once and wait.

## Expected
The sheet stays closed, and the week shows the new recipe.

## Cause
`meal_planner/app/static/js/views/planner.js`, `on('swapMeal')` ends with `return mealMenu(p.id);` without checking that the sheet is still open.

## Fix idea
Call `mealMenu` only while the dialog is open and still shows this meal. A UI test that closes the sheet while the request is held. Release: Essensplaner patch.
