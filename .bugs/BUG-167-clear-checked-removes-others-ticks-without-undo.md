# BUG-167 — „Erledigte entfernen“ also removes what another phone has just ticked, without undo

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-108; the same before that fix)
- **Test cases:** none yet

## What happens
The server removes everything ticked, also items this phone still shows as open. The message doesn't count them, and „Rückgängig“ doesn't bring them back.

## Steps to reproduce
1. Phones A and B show the list, „Kaffee“ is ticked. B ticks „Brot“.
2. Before A has fetched the list again (up to 5 s), A taps „Erledigte entfernen“, then „Rückgängig“. „Brot“ is gone.

From the code, not tried: offline, this lasts until A is back online.

## Expected
Only what this phone showed as ticked is removed; what another phone ticked meanwhile stays on the list as ticked.

## Cause
`clear_checked` in `meal_planner/app/shopping.py` clears all ticked items; the queued `clear` in `shopping-store.js` names none.

## Fix idea
Send the (name, unit) pairs with the clear; the server removes those of them that are ticked. A queued `clear` without them (made by the version before) keeps clearing everything ticked. API and UI tests. Release: Essensplaner patch.
