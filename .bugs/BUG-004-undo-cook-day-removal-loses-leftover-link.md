# BUG-004 — Undoing the removal of a meal-prep cook day doesn't relink its leftover days

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-PLAN-012 (in .tests/essensplaner/06-planner.md)

## What happens
Removing a meal-prep cook day turns its leftover days into ordinary meals (intended). „Rückgängig“ plans the cook day again with all its servings, but the leftover days stay ordinary meals. The plan now cooks the full amount on the cook day and again on each former leftover day, and „Woche auf die Einkaufsliste“ buys the leftovers a second time.

## Steps to reproduce
1. Plan a recipe as meal prep: cook day Monday (6 servings, on the shopping list), leftovers Tuesday and Wednesday.
2. Monday ⋮ → **Entfernen**.
3. Tap **Rückgängig** in the toast.
4. Tap **Woche auf die Einkaufsliste**.

## Expected
After the undo the plan is as before step 2: Tuesday and Wednesday show „Reste vom Mo“, Monday shows „Meal Prep“, and the week's list buys the recipe once.

Actual: Monday is back with 6 servings and on the list, but Tuesday/Wednesday stay ordinary meals with their own cart chip; step 4 puts them on the list too.

## Cause
`meal_planner/app/static/js/views/planner.js:314-333` (`deletePlan`): the undo only re-creates the removed entry; it passes `p.leftover_of` (which restores a removed *leftover* day) but knows nothing of the entries that pointed to the removed cook day:
```js
const again = await api('plan', 'POST', { day: p.day, recipe_id: p.recipe_id, servings: p.servings, meal: p.meal, leftover_of: p.leftover_of })
```
The server unlinks them when the cook day is deleted, `meal_planner/app/plan.py:146` (`delete_entry`):
```python
run(c, "UPDATE plan SET leftover_of=NULL WHERE leftover_of=?", pid)
```
and there is no way to link an existing entry again: `leftover_of` exists only on `PlanIn` for new entries (`meal_planner/app/models.py:145`).

## Fix idea
Before deleting, remember the leftover entries in the frontend: `const leftovers = entries.filter((e) => e.leftover_of === p.id)`. In the undo, after re-creating the cook day, delete each of them and post them again with `leftover_of: again.id` (same day, servings, meal, thaw), as the undo of a leftover day already does. Alternatively let `DELETE api/plan/{id}` return the unlinked ids and accept `leftover_of` in the plan update (`PUT api/plan/{id}`), checked like `plan.plan_recipe` does (`plan.py:76-81`); this keeps the ids.
- Tests: `meal_planner/tests/test_ui.py` flow (meal prep, remove cook day, undo → both leftover days show „Reste vom …“, „Woche auf die Einkaufsliste“ lists the recipe once); if the API changes, `tests/test_api.py` next to `test_deleting_the_cook_day_turns_leftovers_into_meals`.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
