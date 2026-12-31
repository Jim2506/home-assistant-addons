# BUG-191 — An item with a name over 200 characters from the HA to-do list can't be ticked in the app and blocks „Erledigte entfernen“

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-167)
- **Test cases:** none yet

## What happens
Very rare: the app itself can't add such a name, but the HA to-do list can. „Erledigte entfernen“ then says „Nicht gespeichert: Ungültige Eingabe: Artikel 2. Name“ and removes nothing. Before [BUG-167](BUG-167-clear-checked-removes-others-ticks-without-undo.md) was fixed, the clearing worked, but its undo was refused for the same reason.

## Steps to reproduce
1. Add an item with 226 characters through the HA to-do list.
2. Tick it and another item in HA.
3. Tap „Erledigte entfernen“ in the app.

## Expected
Every item on the list can be ticked, removed and brought back.

## Cause
The requests allow at most 200 characters for `name` (`RequiredText` in `meal_planner/app/models.py`), while `TodoStore.add()` in `app/shopping.py` takes any name.

## Fix idea
Shorten the name in `TodoStore.add()` to the same limit and check what the next sync makes of the shortened name, or drop the limit for the requests that only name an existing item. Test in `tests/test_todo_sync.py`. Release: Essensplaner patch.
