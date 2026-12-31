# BUG-123 — An invalid number in „Portionen“ is replaced without a word when a meal is planned or changed

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, by the verification of feature 0009 at commit `9906bee` (reproduced in the browser)
- **Test cases:** none yet

## What happens
„2,5“, „abc“ or „0“ in „Einplanen“ closes the sheet and plans the recipe's servings. In the ⋮ dialog, „Speichern“ closes the dialog and keeps the old number. „Reste einplanen“ (feature 0009) does the same as „Einplanen“.

## Steps to reproduce
1. Planer → „+“, choose a recipe with 5 servings, enter „2,5“ in „Portionen“, tap „Einplanen“: 5 portions are planned.
2. ⋮ on that meal, enter „abc“, tap „Speichern“: the dialog closes, still 5 portions.

## Expected
A message in the sheet, as „Woche füllen“ has („Portionen: eine Zahl von 1 bis 100.“). An empty field may keep meaning the recipe's servings.

## Cause
`+$('#ps').value || null` in `meal_planner/app/static/js/plan-form.js:118` (`savePlan`) and `:159` (`saveLeftovers`), and `+$('#mp').value || null` in `views/planner.js:314` (`saveMeal`): `NaN` and 0 become `null`, which the server reads as "not given".

## Fix idea
- One shared check like the one in `runFillWeek` (`views/planner.js:289`), used by all three. `leftoverForm` needs an error line for it.
- Tests: `tests/test_ui.py`, one case per dialog: the message shows, the sheet stays open, nothing is planned or changed.
- Release: Essensplaner.
