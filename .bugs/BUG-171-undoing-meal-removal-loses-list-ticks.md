# BUG-171 — Undoing the removal of a planned meal loses the ticks on the shopping list

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-088)
- **Test cases:** none yet

## What happens
Removing a planned meal that is on the shopping list takes its ingredients off the list. „Rückgängig“ brings them back, but everything that was ticked or already cleared for this meal is open again and would be bought twice.

## Steps to reproduce
1. Plan a meal and put it on the shopping list.
2. Tick one of its ingredients that no other recipe on the list needs.
3. In the Planer, ⋮ of the meal → remove it, then „Rückgängig“.
4. Open the shopping list: the ingredient is no longer ticked.

## Expected
The list looks as before the removal, as it does after undoing the removal of a recipe on the shopping list itself.

## Cause
`delete_entry()` in `meal_planner/app/plan.py` rebuilds the list and answers only the leftover entries and (since BUG-088) the list recipe, not the ticked and hidden state of the derived items. `rebuild_list()` drops that state together with the items, and the undo in `views/planner.js` calls `api/shopping/restore` without `items`.

## Fix idea
Answer the ticked or hidden derived items that are gone after the rebuild (or whose amount shrank) and send them as `items` with the restore. Not all of them, as `remove_list_recipe()` does: a tick another phone changed between removal and undo would be overwritten. API test in `tests/test_api.py`, UI test for the undo in the Planer. Release: Essensplaner patch.
