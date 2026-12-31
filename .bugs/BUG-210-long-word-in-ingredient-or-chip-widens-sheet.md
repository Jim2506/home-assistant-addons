# BUG-210 — A very long word in an ingredient or a collection makes a sheet scroll sideways

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code and measured)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-196)
- **Test cases:** none yet

## What happens
The sheet is wider than the screen:

| Where | At 320 px | At 390 px |
|---|---|---|
| Recipe, ingredient line | 178 px too wide | 108 px |
| ⋮ of a planned meal, chip under „Liegt im Tiefkühler“ | 88 px | 18 px |
| Recipe, collection chip | 56 px | fits |

## Steps to reproduce
1. Give a recipe the ingredient „Donaudampfschifffahrtsgesellschaftskapitänskuchen“, or put it into a collection of that name.
2. Open the recipe, or ⋮ of the planned meal, on a phone.

## Expected
The word breaks. Only single words of about that length are affected.

## Cause
The ingredient line and `.chip` have no `overflow-wrap`; `shared/app/static/css/base.css` has it for the titles of sheets only (BUG-196). In the ⋮ sheet the circle beside the text (BUG-098) takes another 32 px.

## Fix idea
Not tried: `overflow-wrap: anywhere` for the ingredient's text and for `.chip` in a sheet. A chip in a scrolling row must not start to break ordinary words. A change of `base.css` is a change of both add-ons.
