# BUG-074 — An undo that waited for the answer goes out after later changes and can overwrite them

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-28, during `/bugfix` (the verifier of BUG-059; checked in the code by the session)
- **Test cases:** none yet

## What happens
Offline, Rückgängig on a body value before the shown period is kept as a mark on the queued change (BUG-059). When the change's answer arrives, the undo requests are appended at the end of the queue, behind changes made later. If one of those later changes edited the same day, the undo then puts back the value from before the first change and wipes the later edit. (Before BUG-059 the undo also came after `await answer` and was appended the same way.)

## Steps to reproduce
1. Offline, Bericht → Gewicht: save a value onto a day before the shown period, tap Rückgängig.
2. Set the period to 90 days, edit that same day again.
3. Go online: the day shows the value from before step 1, not the edit of step 2.

## Expected
The later edit wins (or the undo runs before it).

## Cause
`nutrition_tracker/app/static/js/store.js` `flush()` (~:354):
```js
if (undo) put('queue', [...queue(), ...measureUndo(op.req, answer.was, undo.from_value).map(...)]);
```

## Fix idea
Insert the undo requests where the original change stood (at the queue's front, since it was just sent), so they go before later changes; or drop the undo when a later queued change touches the same day. A UI test as in the steps. Release: Ernährungstagebuch patch.
