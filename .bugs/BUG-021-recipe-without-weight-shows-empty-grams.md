# BUG-021 — A recipe of only items without a product shows „pro Portion ( g)“ and „zusammen 0 g“

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-REC-005 (in .tests/ernaehrungstagebuch/06-recipes.md)

## What happens
An own recipe made only of quick items (no product, values per piece; decision 0075) has no weight. Its sheet shows „pro Portion ( g)“ with empty parentheses and „2 Portionen, zusammen 0 g und 300 kcal.“

## Steps to reproduce
1. Rezepte → new recipe with only items „ohne Produkt“ (e.g. „Honig“ 40 kcal × 1), 2 Portionen → save.
2. Open the recipe.

## Expected
No grams where none are known: „pro Portion · Fett … g“ and „2 Portionen, zusammen 300 kcal.“

## Cause
- `nutrition_tracker/app/static/js/views/recipes.js:76-77`:
```js
<small>pro Portion (${num(r.portion_grams)} g) · Fett …
<p …>${num(r.servings)} … zusammen ${num(r.grams)} g${r.total_grams ? ' (fertig gewogen)' : ''} und …
```
- `nutrition_tracker/app/nutrition.py:18-19` — quick items have `grams` 0, so `grams = 0` and `portion_grams = None`; `num(null)` is `''` (`static/js/format.js:43`). The entry form already handles it: `entry-form.js:164` `${recipe.portion_grams ? \` (${num(recipe.portion_grams)} g)\` : ''}`.

## Fix idea
- In `recipeDialog`, show `(… g)` only when `r.portion_grams`, and `zusammen … g` only when `r.grams`.
- Tests: `nutrition_tracker/tests/test_ui.py` — a quick-items-only recipe's sheet contains no „( g)“ and no „0 g“.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
