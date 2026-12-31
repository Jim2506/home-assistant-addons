# BUG-097 — A double tap on „Entfernen“ breaks the undo of a cook day

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, during the analysis of feature 0008 at commit `4616df0`; reproduced in Edge against the running app
- **Test cases:** none yet

## What happens
The second tap sends a second DELETE, which answers without any leftover days. Its toast replaces the first one, so „Rückgängig“ brings the cook day back but no longer links its leftover days. They stay ordinary meals, and „Woche auf die Einkaufsliste“ buys them again (this last step follows from the code, it was not run).

## Steps to reproduce
1. Plan a recipe with „Meal Prep“ on Monday and Tuesday.
2. Slow the network down (400 ms was enough).
3. Monday's ⋮ → double tap „Entfernen“ → „Rückgängig“.
4. Tuesday is an ordinary meal (`leftover_of` is null).

## Expected
One removal; the undo restores the link, as BUG-004 fixed for a single tap.

## Cause
`meal_planner/app/static/js/views/planner.js:317-319`: `on('deletePlan')` doesn't run through `once()`. `delete_entry` (`meal_planner/app/plan.py:161-168`) accepts an entry that is already gone and answers `leftovers: []`.

## Fix idea
- Wrap the handler in `once(el, …)` (decision 0098). Optionally answer 404 for an entry that is gone.
- Tests: `tests/test_ui.py`, a delayed DELETE and two taps send one request, and the undo links the leftover day again.
- Release: Essensplaner. Features 0008 and 0009 change the same file; `saveMeal` lacks `once()` too, which 0008 covers.
