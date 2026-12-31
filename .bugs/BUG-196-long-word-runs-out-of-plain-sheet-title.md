# BUG-196 — A long word in the title of a sheet without buttons beside it runs out of the sheet

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-158)
- **Test cases:** none yet

## What happens
The title is cut off at the edge of the sheet.

## Steps to reproduce
1. Make a recipe „Donaudampfschifffahrtsgesellschaftskapitänskuchen“.
2. Essensplaner: ⋮ of the planned meal. Ernährungstagebuch: „Zutaten einzeln eintragen“ (478 px wide in 280 px at 320 px).

## Expected
The word breaks.

## Cause
The plain `h3` rule in `shared/app/static/css/base.css` has no `overflow-wrap`. [BUG-158](BUG-158-long-word-in-sheet-title-under-button.md) is about the titles with a button beside them.

## Fix idea
`overflow-wrap: break-word` for `dialog h3`. UI test. Release: both, patch.
