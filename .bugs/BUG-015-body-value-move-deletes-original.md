# BUG-015 — Moving a body value with an out-of-range value deletes the original

- **Add-on:** Ernährungstagebuch
- **Severity:** high
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-BODY-012 (in .tests/ernaehrungstagebuch/08-body-and-report.md)

## What happens
In the Bericht, editing a weight (or Hüfte/Taille) and changing both its „Tag“ and its value to something the server refuses (e.g. 500 kg) deletes the value on the original day. The new value is refused, so the person ends up with no value at all. The „Nicht gespeichert: …“ toast replaces the „Gewicht gespeichert“ toast with its „Rückgängig“, so there is no way to undo.

## Steps to reproduce
1. Bericht → Gewicht; have 86 kg on day A (5 days ago).
2. Tap the row of day A, set „Tag“ to day B (3 days ago) and the value to „500“ → **Speichern**.
3. Wait for the toast, then reload the Bericht.

## Expected
The out-of-range value is refused before anything is sent (or at least the original is kept): „Gewicht muss zwischen 20 und 400 kg liegen.“ shows and day A still has 86 kg.

## Cause
`nutrition_tracker/app/static/js/views/report.js:142-153` — a move is two independent queued changes, DELETE first:
```js
if (from && from.day !== day) send(kind, from.day, 'DELETE');
send(kind, day, 'PUT', { value });
```
The client only checks `value > 0` (`report.js:187`, `if (!day || !(value > 0)) …`); the range is checked only on the server, `nutrition_tracker/app/routes/body.py:28-31` (`MEASURE_RANGE`, 400 „… muss zwischen … liegen.“). `store.js` `flush()` (`static/js/store.js:306-340`) sends the DELETE (200), then the PUT gets 400, which `refused()` treats as final: the change is dropped and `rejectedFn` runs (`static/js/app.js:44`, `toast(\`Nicht gespeichert: ${e.message}\`, { ms: 8000 })`). `toast()` in `shared/app/static/js/ui.js:155-165` has a single element and replaces the undo toast.

## Decision by the user (2026-12-23)
Range check on the phone before anything is queued, plus a move endpoint: the move is one server call (PUT on the new day with `from_day`, done in one transaction), so it is all or nothing, also through the offline queue. This overrides the options in "Fix idea".

## Fix idea
- Check the range on the phone before queuing anything: move `MEASURE_RANGE` to the client (e.g. as the 4th/5th element of the `kindOf` tuples in `report.js`) and show „Gewicht muss zwischen 20 und 400 kg liegen.“ in `#mm` / `#qm`, for both `saveMeasureDialog` and `saveToday`.
- Make the move order safe: send the PUT on the new day first and the DELETE of the old day only after (the queue is sent in order, and a refused PUT should drop the following DELETE). Simplest: a server endpoint or body field for a move (`PUT api/measurements/{kind}/{day}` with `from_day`, done in one transaction), so it is all or nothing.
- Tests: `nutrition_tracker/tests/test_body.py` for a move endpoint (refused value leaves the old day); `nutrition_tracker/tests/test_ui.py` for the dialog refusing 500 kg without sending, and for a move whose PUT is refused keeping day A.
- Release: patch bump of the Ernährungstagebuch (0.15.4 → 0.15.5) with a CHANGELOG entry.
