# BUG-189 — A recipe imported while someone types in the search doesn't appear until the page is drawn again

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code, not tried)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-174)
- **Test cases:** none yet

## What happens
The toast says that the recipe was imported, but searching for it finds nothing until the page is opened again.

## Steps to reproduce
1. Start an import and type in „Rezepte durchsuchen“ until the toast shows.
2. Search for the new recipe.

## Expected
It is found.

## Cause
`meal_planner/app/static/js/views/import.js` skips the redraw while a field has the focus and never makes up for it.

## Fix idea
Call `refreshPage()` of `core.js` there ([BUG-174](BUG-174-search-loses-focus-when-facts-arrive.md)): it draws only the cards while someone types. UI test. Release: Essensplaner patch.
