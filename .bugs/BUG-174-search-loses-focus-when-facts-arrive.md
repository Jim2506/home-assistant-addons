# BUG-174 — The keyboard closes while typing when „Zeiten und Nährwerte ermitteln“ or a bulk run ends

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-095)
- **Test cases:** none yet

## What happens
The typed text stays, but the field loses the focus, so the phone's keyboard closes. Seen in the search of Sammlungen (one recipe and the bulk run) and in „Artikel hinzufügen“ of the shopping list (one recipe).

## Steps to reproduce
1. Open a recipe, tap „Zeiten und Nährwerte ermitteln“ and close it.
2. Type in „Rezepte durchsuchen“ until the answer arrives.

## Expected
The field keeps the focus.

## Cause
The plain `render()` at the end of `fillFacts` (`meal_planner/app/static/js/views/recipe.js`) and in `refreshFacts()` (`views/collections.js`) replaces `#app`. From the code, not tried: `refreshTidy()` in `views/ingredients.js` does the same to its filter field.

## Fix idea
Use `render({ unless })` while a field on the page has the focus, as for BUG-055 and BUG-060. UI tests. Release: Essensplaner patch.
