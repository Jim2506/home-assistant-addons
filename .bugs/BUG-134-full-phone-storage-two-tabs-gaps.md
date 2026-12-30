# BUG-134 — With the phone's storage full, rare cases with two tabs or a closed page still go wrong

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (the first three seen in Node runs with the real `store.js`, the last from the code)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-105)
- **Test cases:** none yet

## What happens
[BUG-105](BUG-105-full-phone-storage-loses-change.md) keeps in the page's memory what doesn't fit into the phone's storage. With a full storage these cases remain:

1. **An undo is lost.** Tab A marks a waiting body value as undone („Wird rückgängig gemacht, sobald …“), the mark fits only into its memory, and tab B sends the change: the value stays on the server and nobody says so. The same before BUG-105.
2. **An own edit is refused** with „auf einem anderen Gerät geändert“, because one tab's older days in memory hide newer ones. The person is told (37 of 6,891 stress runs; never with normal storage).
3. **A changed entry gets its first values back.** The page is closed while the entry of a parked barcode, held only in memory, is on its way: the barcode is looked up again and overwrites a change made in those seconds (1 of 2,642 runs).
4. **A day shows without an entry** after reopening, while Home Assistant can't be asked, if the days didn't fit after the entry was sent. The server has it. The same before BUG-105.

## Steps to reproduce
A `localStorage.setItem` that throws above a certain size, two tabs, and the steps of each case.

## Expected
The undo takes place or the app says it can't; own edits aren't refused; nothing older comes back.

## Cause
`nutrition_tracker/app/static/js/store.js`: `unsaved` and `memory` belong to one page and other tabs don't know of them.

## Fix idea
For 1, say „Rückgängig ist hier nicht mehr möglich.“ when the change is gone and the mark was only here (as BUG-073). For 2, drop the days in memory when another tab stores them (`storage` event). 3 and 4 may stay as they are; decide when fixing. Release: Ernährungstagebuch patch.
