# BUG-059 — The promised undo of a body value before the shown period is lost on a reload

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.16.1 (/bugfix, 2026-12-28)
- **Found:** 2026-12-23, during `/bugfix` (the verifier of BUG-045)
- **Test cases:** none yet (closest: `test_undo_of_a_move_made_offline_waits_for_the_answer` in nutrition_tracker/tests/test_ui.py)

## What happens
Offline, a body value is saved or moved onto a day before the Bericht's shown period, and the person taps Rückgängig. Since BUG-045 the toast says „Wird rückgängig gemacht, sobald Home Assistant erreichbar ist.“ If the page is reloaded or closed before the connection returns, the undo is dropped silently and the change goes out as it was, against what the toast promised. (Within the shown period the undo is queued at once and survives a reload.)

## Steps to reproduce
1. Bericht → Gewicht, period 7 days; go offline.
2. Edit a value and set its Tag to a day 60 days ago, Speichern.
3. Tap Rückgängig: the toast „Wird rückgängig gemacht, …“ appears.
4. Reload, go online: the value is on the day 60 days ago, not undone.

## Expected
The undo happens as promised, or the person is told it was dropped.

## Cause
`nutrition_tracker/app/static/js/views/report.js` `saveMeasure()`: for a day before the period (`known` false), the undo waits on `answer`, the promise of `store.js` `change()`, which "lives in this page only" (`store.js:281-282`). After a reload it never resolves, and nothing about the pending undo is kept.

## Fix idea
Queue the undo as its own change that refers to the original one (e.g. `{undo_of: <change id>}`); the server answers it from the `measurements.change` / `was` columns BUG-045 added. Or keep a small persisted record of the pending undo and resolve it when the original change's answer arrives after the reload.
