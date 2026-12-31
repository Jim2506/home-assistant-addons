# BUG-222 — After a failed barcode search, the scan sheet still says it is searching

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-219 and BUG-220)
- **Test cases:** none

## What happens
When the search for a scanned or typed barcode fails with anything but „unknown“ (Open Food Facts can't be reached, too many requests, or the Ernährungstagebuch is stopped), the error appears, but the hint above it keeps its spinner and „<EAN> wird gesucht …“. In the Essensplaner the same can happen when linking the found product fails.

## Steps to reproduce
1. Open the scan sheet and type a valid EAN while Open Food Facts answers with an error.
2. Tap „Suchen“.

## Expected
No spinner and no „wird gesucht …“ once the answer is there.

## Cause
`found()` in `shared/app/static/js/product-form.js` writes the spinner into `#sh` and never resets it on the error paths (`return scanMessage(e.message)`, and when `then()` fails).

## Fix idea
Put the hint back in the `catch` and when `then()` fails. UI test with a stubbed 502 in both add-ons. Release: both patch.
