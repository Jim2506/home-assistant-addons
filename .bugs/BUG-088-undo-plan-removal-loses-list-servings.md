# BUG-088 — Undoing the removal of a planned meal loses the portions set on the shopping list

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, during the analysis of feature 0009 at commit `4616df0` (read in the code, not reproduced in the app)
- **Test cases:** none yet

## What happens
A meal whose portions were changed on the shopping list comes back on the list with the plan's portions after „Entfernen“ and „Rückgängig“, so the amounts are wrong.

## Steps to reproduce
1. Plan a meal with 2 portions and put it on the list.
2. Raise it to 4 portions on the shopping list.
3. Planer → ⋮ → „Entfernen“ → „Rückgängig“.
4. The list has it with 2 portions.

## Expected
4 portions, as before the removal. The list keeps its own servings (decision 0028).

## Cause
The undo posts only the plan id (`meal_planner/app/static/js/views/planner.js:333`), so `list_plan_entry` falls back to the plan's servings (`servings or p[0]["servings"]`, `meal_planner/app/shopping.py:205`). A choice made in „Was brauchst du?“ (`excluded`) is lost the same way.

## Fix idea
- Have `DELETE api/plan/{id}` return the removed list row, and put it back with the new plan id.
- Tests: `tests/test_api.py` and `tests/test_ui.py`, the list's servings survive the undo.
- Release: Essensplaner.
