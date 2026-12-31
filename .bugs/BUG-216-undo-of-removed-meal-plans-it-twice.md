# BUG-216 — „Rückgängig“ after removing a meal can plan it twice when the answer is slow

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-104)
- **Test cases:** none yet

## What happens
The removed meal is back twice, in the app and on the server.

## Steps to reproduce
1. Remove a meal in the Planer and tap „Rückgängig“.
2. Let the server save `POST api/plan` but answer only after 9 s (the app gives up after 8 s).

## Expected
The meal is back once.

## Cause
`meal_planner/app/static/js/views/planner.js`, `on('deletePlan')`: the `.catch` behind the first `POST api/plan` is meant for a cook day that is gone meanwhile, but it also catches a timeout and every other error and sends the meal a second time.

## Fix idea
Try again without `leftover_of` only if it was set and the server refused it. Any other error is shown, and the week is drawn again so that a meal saved in spite of it shows.
