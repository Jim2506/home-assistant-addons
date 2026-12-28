# BUG-066 — A remembered or entered portion that was deleted from the product turns the amount into grams

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-28, during `/bugfix` (the fixer of BUG-058; checked in the code by the session)
- **Test cases:** NT-ADD-005 in .tests/ernaehrungstagebuch/04-adding-food.md (closest)

## What happens
The amount form starts from the last amount the person entered for a product (`last_amount`, `last_unit`, `last_portion`), or, when an entry is edited, from that entry. If that unit was a portion („Scheibe“) that has since been deleted from the product, the Einheit select has no such option and shows its first one, g, while Menge keeps the number: „2 Scheiben“ becomes „2 g“. Same cause as BUG-058, which only covered the amount kept across „Produkt bearbeiten“.

## Steps to reproduce
1. Enter a product with a portion „Scheibe“ as „2 Scheiben“.
2. Produkte → the product → delete the portion „Scheibe“, save.
3. Add the product again (or edit the entry from step 1): the form shows Menge 2, Einheit g.

## Expected
A fresh form whose remembered unit is gone starts with the default amount and unit. An entry being edited keeps its amount in grams (its stored `grams`), not the portion count as grams.

## Cause
`nutrition_tracker/app/static/js/views/entry-form.js:155-158`:
```js
const last = item && item.last_amount != null ? { amount: item.last_amount, unit: item.last_unit, portion: item.last_portion } : null;
const current = entry || last || ...;
const unitKey = keep ? keep.unit : current.unit === 'portion' ? `portion:${current.portion}` : current.unit;
```
`unitKey` isn't checked against `unitOptions(basis, isRecipe)`; `last_*` come from the last diary row (`app/routes/favorites.py:80`).

## Fix idea
In `amountForm`, when `unitKey` from `current` is not among `unitOptions(...)`: for `last`, fall back to the default (as without `last`); for `entry`, show the entry's grams with unit g. Use the same check as BUG-058's fix. A UI test next to BUG-058's `test_a_kept_portion_deleted_in_the_product_falls_back_to_the_default_amount`. Release: Ernährungstagebuch patch.
