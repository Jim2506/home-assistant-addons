# BUG-218 — When „Rückgängig“ of „Woche füllen“ fails halfway, the Planer still shows meals that are gone

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code; „Woche füllen“ reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-216)
- **Test cases:** none yet

## What happens
The error message shows, but the week isn't drawn again: it still has meals the undo has already removed.

## Steps to reproduce
1. Fill a week with „Woche füllen“ and tap „Rückgängig“.
2. Let the second `DELETE api/plan/{id}` answer 500: the page shows 7 meals, the server has 6.

By reading the code, the undos after copying the previous week, after putting a week on the list and of the cart chip do the same.

## Expected
The week shows what is planned, as after „Rückgängig“ of a removed meal (BUG-216).

## Cause
`meal_planner/app/static/js/views/planner.js`, `on('runFillWeek')`, `on('copyWeek')`, `on('weekToList')`, `on('toggleCart')`: `render()` only runs when every request has worked.

## Fix idea
`try { … } finally { await render(); }`, as in `on('deletePlan')`.
