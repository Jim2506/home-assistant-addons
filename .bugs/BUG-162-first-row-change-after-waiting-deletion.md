# BUG-162 — A waiting deletion of the last value before the period gives the first row of the Bericht a wrong change

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (read in the code, not reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-122)
- **Test cases:** none yet

## What happens
Until the deletion is sent, the first row's change is worked out from the very first value.

## Steps to reproduce
1. Have weights 90, 75, 60 and 5 days ago, with „1 Monat“ and „3 Monate“ both opened once.
2. Offline, delete the value from 60 days ago under „3 Monate“.
3. Switch to „1 Monat“ and look at the row from 5 days ago.

The first and the latest value are affected in the same way (the verifier of BUG-122, from random runs, not clicked through; the same before that fix): with no start weight in the profile and weights 100, 80, 60 and 5 days ago, delete the one from 100 days ago offline, then open „1 Monat“: „seit Start“ counts from the value 60 days ago. With weights only 100, 80 and 60 days ago, delete the one from 60 days ago: „1 Monat“ shows the value from 100 days ago as the latest.

## Expected
The change to the value from 75 days ago, or no change while it isn't known.

## Cause
`withWaiting()` in `nutrition_tracker/app/static/js/store.js`: the report names only one value before the period (`before`, BUG-122). Once that is deleted, the next one is unknown and `lastBefore` falls back to `first`. Before BUG-122 the change was worked out from the deleted value, so it was wrong then too.

## Fix idea
One rule for all three: leave out a figure (the row's change, start, latest and what is worked out from them) while the day it rests on is deleted or moved by a waiting change and the next one isn't known. Show no change on that row while `r.before`'s day is deleted by a waiting change and `r.before` isn't also `r.first`. Very rare, so parking it is reasonable. Row in the table test of `withWaiting`. Release: Ernährungstagebuch patch.
