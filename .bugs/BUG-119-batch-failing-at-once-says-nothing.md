# BUG-119 — A batch run that fails at once says nothing

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-069, reproduced in a browser test for „Zeiten und Nährwerte“)
- **Test cases:** none yet

## What happens
After „Im Batch“ the dialog closes. If sending the batch fails before the start is answered, nothing else appears. The error is stored and shown only when the app is reloaded or comes back to the foreground.

## Steps to reproduce
Make `claude.submit_batch` raise at once and let the batch thread end before the POST is answered (forced in a test with `state.batches.join()` after the start). Then ⋮ → „Ermitteln“ → „Im Batch“: no toast, while `GET api/facts` has `batch: null` and a `batch_result` with the error. How often it happens unforced isn't known.

## Expected
The toast with what wasn't possible shows right away.

## Cause
`refreshFacts()` in `meal_planner/app/static/js/views/collections.js` leaves batch starts out of "a run that ended before its start was answered" (`!start.batch`) and never looks at `batch_result` then. The same condition is in `views/ingredients.js` (BUG-052; read, not tried).

## Fix idea
In both views, when the start was a batch and the answer has neither `running` nor `batch`, show the result through `unseenBatch(kind, batch_result)`, which prevents a repeat. A UI test for each view. Release: Essensplaner patch.
