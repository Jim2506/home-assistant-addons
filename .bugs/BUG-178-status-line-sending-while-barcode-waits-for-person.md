# BUG-178 — „1 Änderung wird übertragen …“ stays as long as a barcode waits for a tap

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-153)
- **Test cases:** none yet

## What happens
With a connection, a barcode marked „Nicht gefunden: antippen zum Anlegen“ counts as a change being sent, although nothing is sent: it waits for the person. The line on top stays until the barcode is entered or discarded. The same goes for „Ohne kcal: ergänzen“ (since [BUG-153](BUG-153-parked-barcode-lost-when-product-has-no-kcal.md)), where it was seen in a screenshot.

## Steps to reproduce
1. Offline, scan an EAN that Open Food Facts doesn't know, „Merken“.
2. Go online, wait for the sync, look at the line on top.

## Expected
No such line, or one that says a barcode needs a tap.

## Cause
`waiting()` in `nutrition_tracker/app/static/js/store.js` counts every parked barcode, and `status()` in `core.js` shows that number.

## Fix idea
Don't count barcodes with `unknown` or `product` in that line. `app.js` also uses `waiting()` to decide whether the 15 s sync runs, and „Ohne kcal“ needs that sync, so separate the two uses. UI test. Release: Ernährungstagebuch patch.
