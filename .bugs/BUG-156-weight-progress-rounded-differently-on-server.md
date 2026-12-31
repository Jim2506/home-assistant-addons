# BUG-156 — The weight progress can change by 1 % once a value is sent

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and calculated)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-150)
- **Test cases:** none yet

## What happens
While a weight waits to be sent, the phone computes the progress and rounds halves up; the server takes the even number.

## Steps to reproduce
Start weight 80, target 70, enter 78,75 offline (12.5 %). The phone computes 13 %, the server 12 % once it is sent.

## Expected
The same number before and after sending.

## Cause
`progress = round(…)` in `nutrition_tracker/app/routes/body.py`, against `Math.round` in `withWaiting` (`nutrition_tracker/app/static/js/store.js`).

## Fix idea
`products.whole()` there (moved to `products.py` with BUG-150). API test. Release: Ernährungstagebuch patch.
