# BUG-014 — The EAN hint says „8 oder 13 Stellen“, but 12 and 14 digits are accepted

- **Add-on:** both
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.42.5 / Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-PROD-005 (in .tests/essensplaner/09-products-and-nutrition.md), NT-ADD-019 (in .tests/ernaehrungstagebuch/04-adding-food.md)

## What happens
A wrongly typed barcode number shows „Die Nummer stimmt nicht. Bitte die Ziffern unter dem Strichcode prüfen (8 oder 13 Stellen).“ The app and the server also accept UPC-A (12 digits) and GTIN-14 (14 digits), common on US imports. A user with a 12-digit code who made a typo is told the code must have 8 or 13 digits.

## Steps to reproduce
1. Produkte → scan → type `03600029145` + a wrong check digit (12 digits) → **Suchen**.

## Expected
„… (8, 12, 13 oder 14 Stellen).“, or a hint without the lengths.

## Cause
`shared/app/static/js/product-form.js:180` (copied to both add-ons):
```js
if (!validEan(ean)) return scanMessage('Die Nummer stimmt nicht. Bitte die Ziffern unter dem Strichcode prüfen (8 oder 13 Stellen).');
```
while `validEan` (`shared/app/static/js/product-form.js:22-23`) accepts `/^(\d{8}|\d{12,14})$/`, like the server's `valid_ean` (`shared/app/off.py:80-82`, lengths `(8, 12, 13, 14)`).

## Fix idea
Change the text in `shared/app/static/js/product-form.js:180` to „Die Nummer stimmt nicht. Bitte die Ziffern unter dem Strichcode prüfen (meist 8 oder 13 Stellen).“ or list all four lengths; run `python tools/sync_shared.py`.
- Tests: update any `test_ui.py` assertions of the old text in both add-ons; `tests/test_shared.py` checks the copies.
- Release: a shipped shared file changes, so patch bumps of both add-ons with a CHANGELOG entry each.
