# BUG-165 — The „Menge“ field in a shopping item's sheet is 26 px wide and shows nothing

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-126)
- **Test cases:** none yet

## What happens
The unit's dropdown takes nearly the whole row. Neither the current amount nor what is typed can be read.

## Steps to reproduce
Put a recipe on the Einkaufsliste and tap the quantity of an item (e.g. „500 g“). `#iq` is 26 px wide with `clientWidth` 0, at 320, 390 and 800 px; `#iun` is 246, 316 and 398 px wide.

## Expected
The amount is readable; amount and unit share the row.

## Cause
`shared/app/static/css/base.css` gives `.input-row input` `flex: 1; min-width: 0`, so its basis is 0, while the `select` beside it keeps the general `width: 100%` of form fields. The markup is `editItem` in `meal_planner/app/static/js/views/shopping.js`. The ingredient rows have their own rule and aren't affected.

## Fix idea
`.input-row select { flex: 1; width: auto; min-width: 0; }`. UI test that `#iq` is wide enough to read, at 320 and 390 px. Release: Essensplaner patch (both, if the rule goes into `base.css`).
