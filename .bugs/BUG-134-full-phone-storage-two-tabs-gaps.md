# BUG-134 — With the phone's storage full, rare cases with two tabs or a closed page still go wrong

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open, parked by the user (2026-12-31) (not before BUG-105's fix is merged, except 1 and 5, which exist today; 1 to 4 seen in Node runs with the real `store.js`, 5 from the code)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-105)
- **Test cases:** none yet

## What happens
The fix of [BUG-105](BUG-105-full-phone-storage-loses-change.md) (on its branch, not merged yet) keeps in the page's memory what doesn't fit into the phone's storage. With a full storage these cases remain:

1. **An undo is lost.** Tab A marks a waiting body value as undone („Wird rückgängig gemacht, sobald …“), the mark fits only into its memory, and tab B sends the change: the value stays on the server and nobody says so. The same before BUG-105.
2. **An own edit is refused** with „auf einem anderen Gerät geändert“, because one tab's older days in memory hide newer ones. The person is told (37 of 6,891 stress runs; never with normal storage).
3. **A changed entry gets its first values back.** The page is closed while the entry of a parked barcode, held only in memory, is on its way: the barcode is looked up again and overwrites a change made in those seconds (1 of 2,642 runs).
4. **A second tab doesn't know that a parked barcode is already being entered**, because the barcode stays stored until its entry is sent. „Verwerfen“ there doesn't stop the entry, or an entry deleted in the first tab comes back because the second one looks the barcode up again (4 of about 26,000 runs).
5. **A day shows without an entry** after reopening, while Home Assistant can't be asked, if the days didn't fit after the entry was sent. The server has it. The same before BUG-105.
6. **A change held only in one tab goes out after a later one from the other tab**, when the storage gets room in between: the older value wins. The person was told that it is only kept until the app is closed. The held change can also be a queued undo; then the person was told only that it waits. `keep()` stores a page's own items all together or not at all, so one that doesn't fit keeps a small undo out too (161 of 25,440 random runs with two tabs and a full storage, 2026-12-31). The same when the other tab still runs an older version, whose changes have no time. And when the changes of a first start don't fit under the person (BUG-132): the page sends its own later ones first (1 of 3,103 runs).

## Steps to reproduce
A `localStorage.setItem` that throws above a certain size, two tabs, and the steps of each case.

## Expected
The undo takes place or the app says it can't; own edits aren't refused; nothing older comes back.

## Cause
`nutrition_tracker/app/static/js/store.js`: `unsaved` and `memory` belong to one page and other tabs don't know of them.

## Decision by the user (2026-12-31)
Parked: these cases need a completely full storage together with two tabs or a page closed at the wrong moment, and stay known limits. Don't fix them, the code for offline changes stays simpler.

## Fix idea
For 1, say „Rückgängig ist hier nicht mehr möglich.“ when the change is gone and the mark was only here (as BUG-073). For 2, drop the days in memory when another tab stores them (`storage` event). For 3 and 4, check before sending such an entry that the barcode is still stored, and skip a barcode in `lookUpParked()` whose entry the days already have. For 6, a time on each change. 5 may stay as it is; decide when fixing. Release: Ernährungstagebuch patch.
