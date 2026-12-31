# BUG-153 — A barcode scanned offline is lost when its product has no kcal

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-096)
- **Test cases:** none yet

## What happens
On the next sync the entry is sent and refused with „Nicht gespeichert: Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.“ The parked barcode is already gone by then, so its EAN, amount and time are lost.

## Steps to reproduce
1. Offline, scan an EAN the phone doesn't know, 50 g, „Merken“.
2. Meanwhile someone else saves a product with this EAN and no kcal.
3. Go back online.

Probably the same (read in the code, not tried): tap an unknown barcode („Nicht gefunden: antippen zum Anlegen“) and save the product without kcal. That also shows „… eingetragen“.

## Expected
The barcode stays in the Tagebuch until its product has kcal, or the amount form opens with the parked amount.

## Cause
`enterParked` in `nutrition_tracker/app/static/js/store.js` doesn't look at `product.kcal` and takes the barcode off the list once the change is queued. Its callers are `lookUpParked` (same file) and `openParked` (`views/diary.js`).

## Fix idea
When `product.kcal == null`, keep the barcode parked with a mark, and let a tap open the product or the amount form with the parked amount, time and meal. UI tests for both ways. Release: Ernährungstagebuch patch.
