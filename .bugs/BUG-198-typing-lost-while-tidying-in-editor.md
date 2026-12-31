# BUG-198 — What is typed in the recipe editor while „Aufräumen“ runs is lost

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-124)
- **Test cases:** none yet

## What happens
„Aufräumen“ asks the model and can take several seconds. What is typed meanwhile in the title, the portions or any other field jumps back to what it was before the tap once the answer arrives. Whoever doesn't notice saves the old values.

## Steps to reproduce
1. Edit a recipe and tap „Aufräumen“ with a slow answer.
2. Change the title to „Chili con Carne“ and the portions to 4.
3. Wait for the answer: „Chili“ and 2 are back.

## Expected
What was typed stays; only the ingredients are tidied.

## Cause
`on('tidyIngredients')` in `meal_planner/app/static/js/views/recipe-editor.js` calls `captureEditor()` only before the request, then draws the editor from that state.

## Fix idea
Call `captureEditor()` again after the answer, before the ingredients are replaced, if the editor is still open for this recipe. Decide what happens to an ingredient changed meanwhile. UI test. Release: Essensplaner patch.
