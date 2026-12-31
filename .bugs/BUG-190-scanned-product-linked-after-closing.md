# BUG-190 — A scanned product is used although the scan sheet was closed during the lookup

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** open (confirmed in code, not tried)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-170)
- **Test cases:** none yet

## What happens
In the Essensplaner, a product scanned for an ingredient is linked to it although the person closed the sheet to cancel.

## Steps to reproduce
1. Recipe → ingredient → „Produkt scannen“, enter a known barcode.
2. Press Escape while the lookup runs.

## Expected
Nothing is linked.

## Cause
`shared/app/static/js/product-form.js` calls `then(product)` after the lookup without checking that the sheet is still open. The Ernährungstagebuch uses the same code: check what happens there.

## Fix idea
Check in the shared file that the sheet is still the same one before calling `then`. `js/sheet.js` of the Essensplaner ([BUG-170](BUG-170-closed-recipe-reopens-after-short-load.md)) could become a shared file for it. UI tests in both add-ons. Release: both, patch.
