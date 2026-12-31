# BUG-197 — At 320 px, the kcal of an ingredient „Ohne Produkt“ can't be read in the recipe editor

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (measured in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-165)
- **Test cases:** none yet

## What happens
The field has 14 px for its text, and „120“ needs 27 px. From 360 px on it is fine.

## Steps to reproduce
On a 320 px wide phone, tap „Bearbeiten“ on a recipe with an ingredient „Ohne Produkt“ of 120 kcal.

## Expected
The number can be read.

## Cause
Amount, ×, the kcal field and „kcal“ share one row (`itemRows` in `nutrition_tracker/app/static/js/views/recipes.js`, the ingredient row in the shared `base.css`).

## Fix idea
Less padding in these two fields, or let the row wrap. UI test at 320 px. Release: Ernährungstagebuch patch (both if `base.css` changes).
