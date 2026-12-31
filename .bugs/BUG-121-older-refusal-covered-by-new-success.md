# BUG-121 — The refusal of an older waiting change is covered by the success toast of a new one

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-071, reproduced in a browser before and after that fix)
- **Test cases:** none yet

## What happens
An entry made offline is refused once the connection is back. If something else is entered at that moment, „Nicht gespeichert: …“ shows and is then replaced by „… eingetragen“. The older entry is gone, and its message was visible only briefly.

## Steps to reproduce
1. Let `PUT api/entries/*` fail with a connection error and enter Haferflocken: it waits.
2. Let the next PUT answer 400 and later ones pass; slow the `GET` requests by 400 ms.
3. Enter Haferflocken again: „Nicht gespeichert“ is replaced by „Haferflocken eingetragen“, and the server has one entry.

## Expected
The refusal of the older change can be read, for its usual 8 s or together with the success message.

## Cause
`flush()` in `nutrition_tracker/app/static/js/store.js` sends the queue in order, so the older change is refused while the page is drawn for the new one. `renderChanged()` in `core.js` ([BUG-071](BUG-071-success-toast-covers-refusal.md)) looks only at its own changes, and `toast()` (shared `ui.js`) replaces the toast that shows.

## Decision by the user (2026-12-31)
One after the other: the refusal stays for its 8 seconds, then the success message shows with its „Rückgängig“. Not both in one message.

## Fix idea
Let `renderChanged()` notice every refusal reported since it started (where `onRejected` is handled in `app.js`). The new change was accepted, so its „Rückgängig“ shouldn't just disappear: show the success toast after the refusal, or both in one message. UI test with an older waiting change that is refused. Release: Ernährungstagebuch patch.
