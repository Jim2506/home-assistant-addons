# BUG-105 — With the phone's storage full, a change is lost while the app says it was saved

- **Add-on:** Ernährungstagebuch
- **Severity:** high (silent data loss, but rare)
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-073, for a body value; checked in the code by the session)
- **Test cases:** none yet

## What happens
When `localStorage` is full, saving a body value shows „Gewicht gespeichert“, but nothing is sent, even with a connection, and the server never gets the value. Diary entries go through the same function, so they should be lost the same way (not tried). The browser gives about 5 MB per origin, which the app shares with Home Assistant's own frontend and the Essensplaner.

## Steps to reproduce
1. Open the Bericht with a connection.
2. In the console, fill the storage: `localStorage.setItem` with growing values until it throws.
3. „Gewicht für einen anderen Tag“ → today → a value → „Speichern“. The toast says it was saved; `GET api/report?kind=weight` doesn't have it.

## Expected
The change is sent, or the app says that it couldn't be saved. Decision [0041](../.docs/decisions/0041-tracker-offline.md) says that with a full storage "the app still works online".

## Cause
`nutrition_tracker/app/static/js/store.js`:
- `put()` catches the storage error and only logs it („Speicher auf dem Handy voll“, `// the app still works online`).
- `change()` keeps the change only through `put('queue', …)`, and `flush()` reads the queue back from `localStorage`, so it never sees it.

## Fix idea
Let `put()` say whether it worked. For the queue (and the parked barcodes), first drop what can be loaded again (the cached reads `get:*`, older days) and try once more; if that fails too, keep the change in memory for this page and send it from there, or show an error instead of „gespeichert“. UI tests with a `localStorage.setItem` that throws, with and without a connection. Release: Ernährungstagebuch patch.
