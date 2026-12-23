# BUG-012 — „Die Zutaten von 5 Rezepte aufräumen?“ uses the wrong case

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-ING-013 (in .tests/essensplaner/05-ingredients-and-cleanup.md)

## What happens
The question before the bulk tidy reads „Die Zutaten von 5 Rezepte aufräumen? …“. After „von“ German needs the dative plural: „von 5 Rezepten“. With one recipe „von 1 Rezept“ is correct.

## Steps to reproduce
1. Have several older recipes not tidied yet.
2. Zutaten → „Ältere Rezepte aufräumen“ → **Aufräumen**.

## Expected
„Die Zutaten von 5 Rezepten aufräumen? Das sind 5 Anfragen an Claude …“

## Cause
`meal_planner/app/static/js/views/ingredients.js:93` uses the nominative helper from line 57:
```js
const recipeCount = (n) => (n === 1 ? '1 Rezept' : `${n} Rezepte`);
...
chooseRun('Ältere Rezepte aufräumen', `Die Zutaten von ${recipeCount(n)} aufräumen? …`, 'startTidy');
```
Line 69 („… Rezepte stammen von früher“) is correct with the nominative.

## Fix idea
At line 93 write `von ${n === 1 ? '1 Rezept' : `${n} Rezepten`}` (or a `recipesDative(n)` helper next to `recipeCount`).
- Test in `meal_planner/tests/test_ui.py` if the dialog text is asserted there (or a table-driven test of the helper).
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
