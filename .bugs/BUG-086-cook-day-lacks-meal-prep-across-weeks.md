# BUG-086 — A Sunday cook day lacks „Meal Prep“ when its leftovers are in the next week

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, during the analysis of feature 0009 at commit `4616df0` (read in the code, not reproduced in the app)
- **Test cases:** none yet

## What happens
The card of a cook day says „· Meal Prep“ after the portions. When all its leftover days lie in the next week, the note is missing.

## Steps to reproduce
1. Planer → plan a recipe on Sunday and Monday with „Meal Prep“.
2. Look at Sunday's week: the card shows only „4 Portionen“.

## Expected
„4 Portionen · Meal Prep“, as DOCS.md says for the first day.

## Cause
`meal_planner/app/static/js/views/planner.js:86` looks for the leftovers in `entries` (`entries.some((e) => e.leftover_of === p.id)`), which holds only the shown week (`planner.js:109-113`).

## Fix idea
- Decide it from the entry itself: `p.eats !== p.servings` (`eats` comes from the server over all weeks, `plan.py:34`).
- Tests: `tests/test_ui.py`, a cook day on Sunday with leftovers on Monday shows „Meal Prep“.
- Release: Essensplaner.
