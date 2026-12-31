# BUG-175 — „Rückgängig“ after „Erledigte entfernen“ can tick a recipe's item again that another phone has just unticked

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-167)
- **Test cases:** none yet

## What happens
The server leaves the item alone when clearing, because it is no longer ticked. The clearing phone still counts it as removed, and its „Rückgängig“ ticks it again. The item is then not bought.

## Steps to reproduce
1. „Mehl“ from a recipe is ticked on phones A and B.
2. B unticks it.
3. Before A has fetched the list (up to 5 s, longer offline), A taps „Erledigte entfernen“, then „Rückgängig“.

The same happens with „Rückgängig“ after „Von der Liste nehmen“: two recipes share a ticked item, one recipe is taken off, another phone unticks the item, then „Rückgängig“ ticks it again (`remove_list_recipe()` answers every ticked item).

## Expected
„Mehl“ stays unticked.

## Cause
`restore_state()` in `meal_planner/app/shopping.py` sets `checked` and `cleared` of derived items without looking at whether they were cleared. Items added by hand are not affected: they are only added when missing.

## Fix idea
When undoing a clearing, restore only derived rows with `cleared=1`. For „Von der Liste nehmen“, answer only the items that are lost with the recipe and send them with `if_gone`, as `delete_entry()` in `plan.py` does since [BUG-171](BUG-171-undoing-meal-removal-loses-list-ticks.md). The undo of „Liste leeren“ needs today's behaviour, so the request has to say which one it is. API test. Release: Essensplaner patch.
