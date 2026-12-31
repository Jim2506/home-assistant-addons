# BUG-183 — A recipe's kcal per portion can be 1 kcal lower than the recipe editor showed

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code; the server's values confirmed)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-163)
- **Test cases:** none yet

## What happens
For 50.9 kcal in 2 Portionen the saved recipe shows 25 kcal pro Portion, the editor before saving 26. It happens for about 0.6 % of the totals and numbers of portions calculated.

## Steps to reproduce
1. New recipe, 2 Portionen, „Ohne Produkt“ with 50,9 kcal.
2. Look at the kcal pro Portion below, then „Speichern“ and look at the recipe.

## Expected
The same number in the editor and in the saved recipe.

## Cause
The server still rounds recipes with Python's `round(…, 1)`, which takes the even digit (25.45 becomes 25.4): `total`, `grams`, `portion_grams` and `per_portion` in `nutrition_tracker/app/nutrition.py`, and the items' grams in `nutrition_tracker/app/recipes.py` (6.25 g becomes 6.2). [BUG-150](BUG-150-tenths-rounded-differently-on-server.md) changed only the entries.

## Fix idea
`products.tenths()` in those places, with a table test against `r1` of `store.js`. Release: Ernährungstagebuch patch.
