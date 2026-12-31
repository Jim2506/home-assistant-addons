# BUG-186 — „Speichern“ tapped while „Anderes Rezept“ is still on its way can store the old recipe's freezer marks

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (read in the code, not reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-140)
- **Test cases:** none yet

## What happens
If the server handles the swap first, the marks „Liegt im Tiefkühler“ of the old recipe land on the new one. An ingredient of the same name is then not bought.

## Steps to reproduce
1. On a slow connection, ⋮ of a planned meal → „Anderes Rezept“.
2. Before the answer, tick an ingredient under „Liegt im Tiefkühler“ and tap „Speichern“.

## Expected
No marks of the old recipe.

## Cause
`change_entry` in `meal_planner/app/plan.py` stores `thaw` without knowing which recipe it was chosen for. The app can't know yet that the swap went through.

## Fix idea
Send the recipe's id with `thaw` and ignore marks for another recipe. API test. Release: Essensplaner patch.
