# BUG-175 — „Rückgängig“ after „Erledigte entfernen“ can tick a recipe's item again that another phone has just unticked

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-167)
- **Test cases:** none yet

## What happens
The server leaves the item alone when clearing, because it is no longer ticked. The clearing phone still counts it as removed, and its „Rückgängig“ ticks it again. The item is then not bought.

## Steps to reproduce
1. „Mehl“ from a recipe is ticked on phones A and B.
2. B unticks it.
3. Before A has fetched the list (up to 5 s, longer offline), A taps „Erledigte entfernen“, then „Rückgängig“.

## Expected
„Mehl“ stays unticked.

## Cause
`restore_state()` in `meal_planner/app/shopping.py` sets `checked` and `cleared` of derived items without looking at whether they were cleared. Items added by hand are not affected: they are only added when missing.

## Fix idea
When undoing a clearing, restore only derived rows with `cleared=1`. The undo of „Liste leeren“ and of removing a recipe needs today's behaviour, so the request has to say which one it is. API test. Release: Essensplaner patch.
