# BUG-087 — The „Portionen fehlen“ sheet doesn't say the shopping list changes when the cook day is in the previous week

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, during the analysis of feature 0009 at commit `4616df0` (read in the code, not reproduced in the app)
- **Test cases:** none yet

## What happens
„N mehr kochen“ normally adds „; die Einkaufsliste geht mit“ when the cook day is on the list. For a leftover day whose cook day is in the week before, the note is missing, although the list is raised all the same.

## Steps to reproduce
1. Household 3; plan a recipe with 4 portions as Meal Prep on Sunday and Monday, both today or later; put Sunday on the list.
2. Open Monday's week and tap „2 Portionen fehlen“.

## Expected
The note is there, since `cook_more` (`meal_planner/app/plan.py:149-158`) raises the list.

## Cause
`meal_planner/app/static/js/views/planner.js:182` looks for the cook day in the shown week only: `entries.find((e) => e.id === p.leftover_of)?.list_id`.

## Fix idea
- Return the cook day's list id with a leftover entry in `plan_rows` (`plan.py:26-41`) and use it here.
- Tests: `tests/test_api.py` for the field, `tests/test_ui.py` for the note across weeks.
- Release: Essensplaner.
