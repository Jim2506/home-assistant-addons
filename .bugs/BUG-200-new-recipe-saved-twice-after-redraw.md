# BUG-200 — A new recipe is saved twice when the editor is redrawn during the save

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-170)
- **Test cases:** none yet

## What happens
Two identical recipes are created.

## Steps to reproduce
1. „Rezept hinzufügen“ → „Manuell eingeben“, enter a title and hold `POST api/recipes`.
2. Tap „Speichern“, then „+ Zutat“, then „Speichern“ again.
3. Let both requests through.

## Expected
One recipe.

## Cause
`once()` locks only the tapped button. `showEditor()` in `meal_planner/app/static/js/views/recipe-editor.js` draws a new, enabled one while the draft has no id yet.

## Fix idea
Remember on the draft that it is being saved, and ignore or disable „Speichern“ until that is done. UI test. Release: Essensplaner patch.
