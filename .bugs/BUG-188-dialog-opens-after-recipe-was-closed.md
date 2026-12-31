# BUG-188 — „Einkaufsliste“, an ingredient or the pencil opens its dialog although the recipe was closed meanwhile

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-170)
- **Test cases:** none yet

## What happens
On a slow connection, someone taps „Einkaufsliste“, an ingredient or the pencil in a recipe and closes the recipe before the answer is there. The dialog then opens by itself over the page.

## Steps to reproduce
1. Open a recipe and hold `GET api/pantry` (or `api/products`, or `api/recipes/1`).
2. Tap „Einkaufsliste“ (or an ingredient, or the pencil), press Escape.
3. Let the request through.

From the code, not tried: the question for the kcal after „Gegessen“.

## Expected
It stays closed.

## Cause
`openDialog()` after an `await` without a check: `checkDialog()` in `meal_planner/app/static/js/views/check.js`, `ingredientProductDialog()` in `views/products.js`, `editRecipe()` in `views/recipe-editor.js`, and `eaten.js`.

## Fix idea
`sheetWatch()` from `js/sheet.js` ([BUG-170](BUG-170-closed-recipe-reopens-after-short-load.md)) at the tap, and stop if it says no. UI tests. Release: Essensplaner patch.
