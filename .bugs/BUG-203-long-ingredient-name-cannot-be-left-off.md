# BUG-203 — „Was brauchst du?“ is refused when an unticked ingredient has a name over 100 characters

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code and reproduced through the API)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-194)
- **Test cases:** none yet

## What happens
422 „Ungültige Eingabe: Weggelassene Zutaten 1.“, and the recipe doesn't go on the list. From the code, freezer marks, „Habe ich immer da“ and product links have the same limit.

## Steps to reproduce
1. Make a recipe with an ingredient name of 150 characters.
2. „Einkaufsliste“, untick it, „Auf die Liste“.

## Expected
The recipe goes on the list without that ingredient.

## Cause
Recipes accept names of 200 characters (`RequiredText`), while `excluded` of `ListRecipeIn` and `ListServingsIn` in `meal_planner/app/models.py` use `IngredientName` (100).

## Fix idea
One length for ingredient names everywhere (a key can be longer than its name: ß becomes ss). API tests. Release: Essensplaner patch.
