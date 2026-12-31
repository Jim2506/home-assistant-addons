# BUG-201 — On „Produkte und Nährwerte“, linking a product closes another dialog opened meanwhile

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-170)
- **Test cases:** none yet

## What happens
On a slow connection, the dialog of a second ingredient closes by itself when the first one's link is saved.

## Steps to reproduce
1. Under „Zutaten ohne Produkt“ tap „Salz“, pick a product and hold `PUT api/ingredients/product`.
2. Press Escape, open „Sahne“ and let the request through.

## Expected
„Sahne“ stays open.

## Cause
The function that `unlinkedIngredient` in `meal_planner/app/static/js/views/products.js` passes on always calls `closeDialog()`. Its `render()` also sets `target` to null, which the dialog that stays open needs.

## Fix idea
Close only if the sheet is still the same one (`still()` from `js/sheet.js`, [BUG-170](BUG-170-closed-recipe-reopens-after-short-load.md)), and keep `target` for the open dialog. UI test. Release: Essensplaner patch.
