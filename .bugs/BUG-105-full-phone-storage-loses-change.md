# BUG-105 — With the phone's storage full, a change is lost while the app says it was saved

- **Add-on:** Ernährungstagebuch
- **Severity:** high (silent data loss, but rare)
- **Status:** open (fix on the branch `fix/BUG-105-full-phone-storage-loses-change`, not merged: failed its verification twice, see Progress)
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

## Progress (2026-12-30, `/bugfix`)
The branch `fix/BUG-105-full-phone-storage-loses-change` (commits 2096817 and 8224d80, on e88d75f) makes room for unsent changes, keeps in the page's memory what still doesn't fit, sends it from there, and says without a connection that it is only kept until the app is closed. With normal storage it behaves as before (over 20,000 random runs against the base), and with a full storage and one tab no change was lost without a notice, except the rare cases in [BUG-134](BUG-134-full-phone-storage-two-tabs-gaps.md). It merged into the run's branch without conflicts. Two points with a full storage **and two tabs** remain, both silent:

1. **An older value wins** (came with 8224d80). `kept()` puts everything another tab stored since behind this page's own changes, also the undo that `flush()` queues right after its change, which belongs before a later edit (BUG-074). Steps: a weight for a day before the shown period, 71 on the server. Tab two, offline: 86, „Rückgängig“ (it waits), then 88. Tab one, storage full, sends 86 and gets a 500, so it counts the try only in memory. Tab two sends 86 and loses its connection before the undo goes out. Tab one sends 88, then 71.
2. **An undo is lost** (came with 2096817). Tab one counts a try in memory; the storage gets room; tab two marks the undo, which is stored; tab one sends the change from its older copy, without the undo.

Tried by the verifier in a copy, for both: the queued undo carries `undoes: op.id`; `wasStored` in `kept()` also accepts `seen.includes(x.undoes)`, while the filter on `items` stays at `x.id`; an own item takes over the `undo` of its stored version. Each point needs a UI test with two tabs.

## Fix idea
Let `put()` say whether it worked. For the queue (and the parked barcodes), first drop what can be loaded again (the cached reads `get:*`, older days) and try once more; if that fails too, keep the change in memory for this page and send it from there, or show an error instead of „gespeichert“. UI tests with a `localStorage.setItem` that throws, with and without a connection. Release: Ernährungstagebuch patch.
