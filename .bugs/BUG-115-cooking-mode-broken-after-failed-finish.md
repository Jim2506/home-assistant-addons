# BUG-115 — After a failed „Fertig“ in the cooking mode, „Zurück“ shows an English error and does nothing

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-081, reproduced in the browser)
- **Test cases:** none yet

## What happens
If Home Assistant can't be reached when „Fertig“ is tapped, the toast says „Keine Verbindung zu Home Assistant“ and the cooking mode stays open, but its state is gone. „Zurück“ then shows „Cannot read properties of null (reading 'r')“ and the step doesn't change. From the code, not tried: the screen may sleep again although the page says it stays on, and the same happens to a step tap while a slow recipe is loading.

## Steps to reproduce
1. Open a recipe with two steps, tap „Kochmodus“, then „Weiter“.
2. Cut the connection (in a test: abort `**/api/recipes/1`).
3. Tap „Fertig“, then „Zurück“.

## Expected
The cooking mode keeps working until the recipe is shown.

## Cause
`stopCooking` in `meal_planner/app/static/js/views/cook.js` calls `letSleep()`, which clears `cook`, before `showRecipe()` has succeeded. `goStep()` then reads `cook.r`.

## Fix idea
Call `letSleep()` only once `showRecipe()` has succeeded, run the action through `once()`, and let `goStep()` do nothing without `cook`. Closing the dialog meanwhile must still release the lock. Release: Essensplaner patch.
