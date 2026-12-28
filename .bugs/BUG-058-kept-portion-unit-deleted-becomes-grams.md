# BUG-058 — A kept portion that was deleted in „Produkt bearbeiten“ turns the amount into grams

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.16.1 (/bugfix, 2026-12-28)
- **Found:** 2026-12-23, during `/bugfix` (the verifier of BUG-047)
- **Test cases:** NT-ADD-005 in .tests/ernaehrungstagebuch/04-adding-food.md

## What happens
Since BUG-047 the amount form keeps Menge, Einheit, Mahlzeit and Uhrzeit across „Produkt bearbeiten“. If the person picked a portion unit (e.g. „Scheibe“) and then deletes that portion in the product form before saving, the kept unit no longer exists. The Einheit select then shows its first option, g, while Menge keeps the typed number: „2 Scheiben“ silently becomes „2 g“. The values line shows the new figure, but nothing points the change out.

## Steps to reproduce
1. Add a product without kcal that has a portion „Scheibe“; the amount form opens with „Produkt bearbeiten“.
2. Choose Einheit „Scheibe“, Menge 2.
3. Tap „Produkt bearbeiten“, add the kcal, delete the portion „Scheibe“, save.
4. Back in the amount form: Menge 2, Einheit g.

## Expected
When the kept unit is no longer offered, the form falls back to the default amount and unit (as for a fresh form), not to the kept number in grams.

## Cause
`nutrition_tracker/app/static/js/views/entry-form.js:158`:
```js
const unitKey = keep ? keep.unit : current.unit === 'portion' ? `portion:${current.portion}` : current.unit;
```
`keep.unit` is used without checking that it is among `unitOptions(basis, isRecipe)`; no `<option>` gets `selected`, so the browser shows the first (g), and `keep.amount` is kept.

## Fix idea
In `amountForm`, use `keep` only when `keep.unit` is among `unitOptions(basis, isRecipe)`; otherwise take amount and unit from `current` (keep Mahlzeit and Uhrzeit). A UI test next to `test_a_product_without_kcal_is_not_entered_until_completed`.
