# BUG-187 — An undo doesn't bring back the tick of an item whose umlaut is spelled in another case

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-171)
- **Test cases:** none yet

## What happens
An item that two recipes spell „Öl“ and „öl“ is one item on the list. After an undo that has to restore its state, it is open again although it was ticked.

## Steps to reproduce
1. Put a recipe with „Öl“ and one with „öl“ in the same unit on the list and tick the item.
2. Remove the first meal in the Planer, then „Rückgängig“.

## Expected
The item is ticked again.

## Cause
`restore_state()` in `meal_planner/app/shopping.py` finds the item with `COLLATE NOCASE`, which knows only ASCII letters. The rest of the list compares names with `name_key()` ([0063](../.docs/decisions/0063-internals.md)).

## Fix idea
Match by `name_key()`, as `check_by_key()` does, also for items added by hand. API test. Release: Essensplaner patch.
