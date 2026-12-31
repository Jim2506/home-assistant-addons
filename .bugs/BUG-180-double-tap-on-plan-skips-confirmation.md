# BUG-180 — A double tap on „Einplanen“ in a recipe jumps to the Planer, and the confirmation goes unseen

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-139)
- **Test cases:** none yet

## What happens
The first tap plans the recipe, and with a fast server the second one hits „Zum Planer“ in the confirmation that has just opened. The meal is planned once, but the person ends up in the Planer.

## Steps to reproduce
1. Open a recipe and tap „Einplanen“.
2. Double-tap „Einplanen“ in the sheet (reproduced with two clicks 150 ms apart).

The same kind, also reproduced: a double tap on „Fertig“ in the last step of the Kochmodus shows the recipe and hits its „Einplanen“, which is in the same place.

## Expected
„Eingeplant für …“ stays with „OK“ and „Zum Planer“.

## Cause
`savePlan` in `meal_planner/app/static/js/plan-form.js` opens a sheet with „Zum Planer“ in the same place. That is another action, so the rule of [BUG-139](BUG-139-second-tap-hits-redrawn-button.md) doesn't apply.

## Fix idea
Ignore taps for a moment on a sheet that has just replaced another one at the same place, or show the confirmation as a toast. UI test. Release: Essensplaner patch.
