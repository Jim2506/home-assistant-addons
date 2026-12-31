# BUG-214 — The message in the recipe editor disappears when the editor is drawn again

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-170); older than that fix
- **Test cases:** none yet

## What happens
After a refused save, the error is gone as soon as the editor is drawn again, e.g. by „+ Zutat“. With a photo that is still being scaled down it happens without another tap, so the person may not see that the recipe wasn't saved. The line „Gespeichert, aber deine Änderungen seitdem noch nicht …“ (BUG-208) disappears the same way; if the save ends while the scanner is open, it never shows.

## Steps to reproduce
1. Edit a recipe and let `PUT api/recipes/1` answer 500.
2. Tap „Speichern“: the error shows.
3. Tap „+ Zutat“: the error is gone.

## Expected
The message stays until the next „Speichern“.

## Cause
`showEditor()` in `meal_planner/app/static/js/views/recipe-editor.js` always draws the message line `#em` empty; the message isn't part of the draft.

## Fix idea
Keep it on the draft, draw it in `showEditor()` and clear it on „Speichern“. UI test.
