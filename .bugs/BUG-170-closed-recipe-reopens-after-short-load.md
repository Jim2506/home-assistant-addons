# BUG-170 — A recipe sheet closed while the recipe is still loading opens again by itself

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-095)
- **Test cases:** none yet

## What happens
On a slow connection, someone taps a star, or „Fertig“ in the Kochmodus, and closes the sheet before the recipe has loaded. The sheet then opens again. BUG-095 fixed only the long wait of „Zeiten und Nährwerte ermitteln“.

## Steps to reproduce
1. Open a recipe and hold `GET api/recipes/1`.
2. Tap a star (or „Kochmodus“, then „Fertig“), then press Escape.
3. Let the request through: the recipe opens again.

From the code, not tried: saving a note takes the same path.

## Expected
The sheet stays closed.

## Cause
`showRecipe()` in `meal_planner/app/static/js/views/recipe.js` calls `openDialog()` after its `await`, whether or not the sheet it was called from is still open.

## Fix idea
In `showRecipe()`, if a dialog was open at the call and has been closed since, don't open one. Opening from a card, where none is open, stays as it is. `mealMenu()` in `views/planner.js` had the same kind of bug ([BUG-140](BUG-140-meal-sheet-reopens-after-swap.md)). UI tests for the stars, „Fertig“ and a note. Release: Essensplaner patch.
