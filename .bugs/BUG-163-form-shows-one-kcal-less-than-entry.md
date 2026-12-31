# BUG-163 — The amount form can show 1 kcal less than the entry it saves

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-150)
- **Test cases:** none yet

## What happens
The form says „84 kcal“, the Tagebuch then „85 kcal“. It affects about 2 % of whole-kcal products with amounts in 5 g steps.

## Steps to reproduce
Create a product with 64 kcal per 100 g, then „Frühstück eintragen“, 132 g. The form shows 84 kcal; after „Eintragen“ the row and the day show 85 kcal.

## Expected
The same number in the form and in the Tagebuch.

## Cause
`showValues()` in `nutrition_tracker/app/static/js/views/entry-form.js` rounds the exact value (84.48 to 84). The entry is first rounded to tenths (84.5) and then shown as 85. From the code, `readItems()`/`showItems()` in the same file and `showRecipeValues()` in `views/recipes.js` do the same.

## Fix idea
Round grams and values to tenths first in these previews: `r1` exported from `store.js`, or through `entryOf`. Table test in `tests/test_ui.py`. Release: Ernährungstagebuch patch.
