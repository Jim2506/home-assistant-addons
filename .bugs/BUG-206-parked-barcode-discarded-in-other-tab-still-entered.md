# BUG-206 — A barcode discarded in another tab is still entered when its product is found

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-153)
- **Test cases:** none yet

## What happens
A scanned barcode that was discarded in a second tab is entered into the diary anyway, with „Brot eingetragen“.

## Steps to reproduce
1. Have a barcode marked „Nicht gefunden: antippen zum Anlegen“ whose product exists by now, and the app open in two tabs.
2. Tap it in the first tab; before the answer of `GET api/products` arrives, discard the barcode in the second tab.

By reading the code, the same happens when it is discarded while the first tab has the create sheet open, and the product is then saved there.

## Expected
It stays discarded.

## Cause
`nutrition_tracker/app/static/js/views/diary.js`, `enterNow()`: it uses the barcode as it was at the tap and doesn't look whether it is still parked. `enterParked()` in `store.js` doesn't either.

## Fix idea
In `enterNow()`, look the barcode up again in `parked()`; if it is gone, close the sheet and only redraw.
