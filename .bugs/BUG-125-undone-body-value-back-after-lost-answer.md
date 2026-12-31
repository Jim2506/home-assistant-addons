# BUG-125 — After a lost answer, an undone body value shows again and can become the "earlier value" of the next undo

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-074, in a browser test; the same before that fix)
- **Test cases:** none yet

## What happens
A body value reached the server, its answer was lost, and its undo waits. If the Bericht loads fresh values before the queue is sent again (up to 15 s), they already contain the undone value. The page shows it, and an edit made then takes it as the value from before.

## Steps to reproduce
1. A day 60 days ago has 85. With „1 Monat“, save 87 for that day; the server stores it, but the answer is lost.
2. Tap „Rückgängig“: „Wird rückgängig gemacht, sobald Home Assistant erreichbar ist.“
3. The connection returns. Open „3 Monate“ at once: the day shows 87.
4. Change it to 88, then tap „Rückgängig“.

## Expected
The day shows 85 in step 3 and has 85 at the end. It has 87 both times. Without the last undo, 88 is kept correctly.

## Cause
`withWaiting()` in `nutrition_tracker/app/static/js/store.js` leaves the undone change out and trusts the report, and `cached()` takes a fresh report while a change that may already have reached the server still waits. `saveMeasure()` in `views/report.js` takes the value before the edit from there.

By reading the code, not tried: another tab that isn't drawn again after the „Rückgängig“ can take the undone value as "before" in the same way.

## Fix idea
Send the waiting queue before loading a fresh report, or let the undo of a later edit wait for the server's `was` as well when the day has an undone change waiting. Test: `test_an_undone_change_sent_again_keeps_a_later_edit` with „3 Monate“ opened before the queue is sent. Release: Ernährungstagebuch patch.
