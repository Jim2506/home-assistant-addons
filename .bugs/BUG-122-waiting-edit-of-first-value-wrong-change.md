# BUG-122 — A waiting edit of the very first body value shows a wrong change on the first row of the period

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code, not reproduced)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-074, by reading the code)
- **Test cases:** none yet

## What happens
While the edit waits to be sent, the change shown on the first row of the period is worked out from the oldest value instead of from the last value before the period. It is right again once the edit is sent.

## Steps to reproduce
1. Have weights 90, 60 and 5 days ago. Open Bericht → Gewicht with „1 Monat“.
2. Offline, save another value for the day 90 days ago with „Gewicht für einen anderen Tag“.
3. Look at the change on the row from 5 days ago.

## Expected
The change stays relative to the value from 60 days ago.

## Cause
`withWaiting()` in `nutrition_tracker/app/static/js/store.js`: outside the period the report has only the first and the latest value, so `lastBefore` is the edited first day. Because that day waits, its value is used for `prev` instead of `first.value - first.change`.

## Fix idea
Use the waiting day only if it is later than the report's `first.day`; that still can't tell when a day between the first value and the period is edited but isn't the last one before it. Or let `GET api/report` answer the last value before the period with its day. Release: Ernährungstagebuch patch.
