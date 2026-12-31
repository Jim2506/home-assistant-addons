# BUG-095 — A recipe closed while „Zeiten und Nährwerte ermitteln“ runs opens again by itself

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-079; not reproduced, checked in the code by the session)
- **Test cases:** none yet

## What happens
„Zeiten und Nährwerte ermitteln“ can take many seconds. If the person closes the recipe meanwhile, or opens another one, its sheet opens again when the request ends. If the request failed, the error toast is shown on the page first and the sheet then covers it.

## Steps to reproduce
1. Open a recipe and tap „Zeiten und Nährwerte ermitteln“.
2. Close the sheet while the request runs.
3. Let `POST api/recipes/<id>/facts` answer (200 or 500): the recipe opens again.

## Expected
The sheet stays closed, or on the other recipe; the page is refreshed, and an error is readable on it.

## Cause
`meal_planner/app/static/js/views/recipe.js`, `on('fillFacts', …)`: `await showRecipe(+el.dataset.id, planned, servings);` runs after every answer, without checking that this recipe's sheet is still open.

## Fix idea
Call `showRecipe` only while the sheet still shows this recipe (e.g. `el.isConnected` and `#dlg` open), else only `render()`. A UI test that closes the sheet while the request is held, for a success and for an error. Release: Essensplaner patch.
