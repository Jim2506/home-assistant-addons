# BUG-045 — Undo of a body value offline gives no feedback; after a retried move it puts back the wrong value

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code; part 2 by reading the code, not reproduced)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fixes of BUG-015 and BUG-016)
- **Test cases:** none yet (closest: NT-BODY-002 and NT-BODY-010 in .tests/ernaehrungstagebuch/08-body-and-report.md, both online)

## What happens
1. **Offline, „Rückgängig“ does nothing visible.** After saving or moving a body value (Bericht → Gewicht, Hüfte or Taille), the toast „Gewicht gespeichert“ offers „Rückgängig“. Offline, tapping it closes the toast and nothing else happens: the value stays, no notice says the undo waits for Home Assistant. The undo is only sent once the change itself has been answered. If the app is closed or reloaded before that, the undo is never sent at all, without a word.
2. **A retried move can return the wrong old value.** If the server saved a value but its answer was lost (connection dropped after the request arrived), the phone keeps the change in its queue and sends it again. On the second request the target day already has the moved value, so the server's `was` is that value, not the day's real earlier value (often none). Undo then:
   - for a move onto an empty day: puts the value back on the old day and leaves it on the new day too (`was != null`, so the "moved back" path isn't taken). Both days then have the value.
   - for a plain save on an empty day: "restores" the new value, so the undo changes nothing.

Part 1 is confirmed in the code. Part 2 is reasoning from the code (the retry and the server's `was`); it was not reproduced, and needs a dropped answer, so it is rare.

## Steps to reproduce
Part 1:
1. Bericht → Gewicht. Go offline.
2. Edit a value in the list and change its Tag (a move), **Speichern**.
3. Tap **Rückgängig** in the toast: nothing visible happens; the list still shows the moved value as waiting.
4. Reload the page before going online: the undo is gone, the move is sent as it was.

Part 2 (reasoning): a move whose answer is lost (e.g. the connection drops right after the request reached the server), then online again so the queue sends it a second time; then **Rückgängig**.

## Expected
1. Offline the undo works at once like the delete's undo does (it is queued after the change), or the toast says why it waits (e.g. „Wird rückgängig gemacht, sobald Home Assistant erreichbar ist.“); it must not be lost on a reload without a word.
2. Undo puts back what the day held before the user's change, whether or not the change was sent twice.

## Cause
`nutrition_tracker/app/static/js/views/report.js:149-164` `saveMeasure()`: the undo first waits for the change's answer, because the old value comes from the server (`was`, BUG-016):
```js
toast(`${label} gespeichert`, { action: 'Rückgängig', run: async () => {
  const sent = await answer;
  if (!sent) return render(); // refused: nothing changed
  if (moved && sent.was == null) send(kind, from.day, 'PUT', { value: from.value, from_day: day }); // moved back
  else {
    restore(kind, day, sent.was);
    if (moved) restore(kind, from.day, from.value);
  }
```
- Part 1: `answer` is the promise from `store.js:283-292` `change()`, which offline resolves only when `flush()` gets the server's answer (`store.js:322-330`), and which "lives in this page only" (`store.js:279-280`): after a reload it never resolves. The toast hides on the tap (`ui.js:163`), so there is no feedback meanwhile. The delete's undo (`report.js:215`) doesn't wait and has neither problem.
- Part 2: `flush()` keeps a change whose request fails with a connection error (`store.js:333-336`) and sends it again later. The server reads `was` inside the request (`nutrition_tracker/app/routes/body.py:36,42`):
```python
old = q("SELECT value FROM measurements WHERE person_id=? AND kind=? AND day=?", ...)
...
return {..., "was": old[0]["value"] if old else None}
```
On the repeated request `old` is the value the first request stored. Nothing tells the server it is the same change.

## Decision by the user (2026-12-23)
Queue undo + safe resend: when the phone knows the day's earlier value (the shown period), the undo is queued at once like any offline change (it survives a reload); otherwise a toast says the undo waits for the connection. The server returns the same earlier value (`was`) when an identical move is sent twice. This picks from the options in "Fix idea".

## Fix idea
- Part 1: offline, show that the undo waits (a toast after the tap), and keep it across a reload, e.g. queue the undo as a change of its own that the flush resolves from the previous answer. Or, when the phone knows the day's value (it is in the shown period, as `withWaiting()` in `store.js` combines it), queue the undo at once and only fall back to `was` for days outside the period.
- Part 2: make the move idempotent for `was`: the phone sends the value it believes the target day had (or the change's id) and the server returns that `was` on a repeat, or the server keeps `was` of the last change per (person, kind, day) and returns it when the same value is sent again with the same `from_day`.
- Tests: `nutrition_tracker/tests/test_ui.py`, offline move + **Rückgängig** shows a notice and, online again, both days are as before; `tests/test_api.py`, the same move sent twice still lets the undo restore the target day's original value.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
